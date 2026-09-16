"use client";

import {
  useCallback,
  useEffect,
  useMemo,
  useState,
  type MutableRefObject,
  type MouseEvent as ReactMouseEvent,
  type RefObject,
} from "react";
import { ArrowUpRight, Cpu, Files, FolderOpen, Maximize2, RotateCcw, Square, Volume2 } from "lucide-react";

import { CenteredOverlay } from "../CenteredOverlay";
import { MessageRenderer } from "../MessageRenderer";
import type { ForgeIrbActionHandler } from "@/types/forgeIrb";
import { toast } from "@/lib/toast";
import {
  copyTextToClipboard,
  extractDisplayRecordExportText,
  filterTranscriptAnnotations,
  formatDisplayTime,
  formatSessionChatMarkdown,
  formatSingleMessageMarkdown,
  getMessageRoleClassName,
  getMessageRoleLabel,
  getMessageTokenUsageOrZero,
  type DisplayRecord,
  type SavedChatMemoryEntry,
  type ThinkingDisplayMode,
} from "./agentChatHelpers";
import { FollowUpBar } from "./FollowUpBar";

interface MessageStreamProps {
  displayRecords: DisplayRecord[];
  focusedIndex: number | null;
  getSavedChatMemoryNotesForMessage: (messageId: string) => SavedChatMemoryEntry[];
  hasModelSelection: boolean;
  hasProject: boolean;
  isFocusedMode: boolean;
  isGenerating: boolean;
  messageRefs: MutableRefObject<Array<HTMLDivElement | null>>;
  messagesEndRef: RefObject<HTMLDivElement | null>;
  needsProviderSetup: boolean;
  onOpenFiles: () => void;
  onOpenModels: () => void;
  onOpenProjects: () => void;
  onClearSaved: (messageId: string) => void;
  onDeleteSaved: (messageId: string, noteId: string) => void;
  onIrbAction: ForgeIrbActionHandler;
  onForkThread: (messageId: string) => void;
  onProposalApproved: () => void;
  onRedo?: () => void;
  onSave: (messageId: string, text: string) => void;
  onSubmitFollowUp: (messageId: string, text: string) => void;
  onUpdateSaved: (messageId: string, noteId: string, text: string) => void;
  readingMessageId?: string | null;
  onReadAloud?: (record: DisplayRecord) => void;
  onStopReading?: () => void;
  scrollContainerRef: RefObject<HTMLElement | null>;
  sessionId?: string | null;
  sessionTitle?: string | null;
  showFollowUpPrompt: boolean;
  showGovernedProgress: boolean;
  showIrb: boolean;
  showReasoning: boolean;
  showTokenUsage: boolean;
  showToolDetails: boolean;
  thinkingDisplay: ThinkingDisplayMode;
}

interface TranscriptContextMenuState {
  x: number;
  y: number;
  messageId: string | null;
}

function EmptyTranscriptState({
  hasModelSelection,
  hasProject,
  needsProviderSetup,
  onOpenFiles,
  onOpenModels,
  onOpenProjects,
}: {
  hasModelSelection: boolean;
  hasProject: boolean;
  needsProviderSetup: boolean;
  onOpenFiles: () => void;
  onOpenModels: () => void;
  onOpenProjects: () => void;
}) {
  const needsModel = needsProviderSetup || !hasModelSelection;
  const title = needsModel
    ? "Connect a model to begin"
    : hasProject
      ? "No response in this project yet"
      : "Select a project to begin";
  const copy = needsModel
    ? "Open Models, connect a provider, then send the first request from the composer."
    : hasProject
      ? "Send the first request to start a session. Forge will keep the response, files, and follow-ups tied to this project."
      : "Choose or create a project so Forge can keep sessions and files together.";
  const chips = needsModel
    ? ["Models", "Provider connection", "First response"]
    : ["Project session", "Files", "Follow-ups"];
  const action = needsModel
    ? { label: "Open Models", icon: Cpu, onClick: onOpenModels }
    : hasProject
      ? { label: "Open Files", icon: Files, onClick: onOpenFiles }
      : { label: "Open Projects", icon: FolderOpen, onClick: onOpenProjects };
  const ActionIcon = action.icon;

  return (
    <div className="workspace-empty-state workspace-empty-state--chat">
      <p className="workspace-empty-state__eyebrow">Workspace ready</p>
      <h2 className="workspace-empty-state__title workspace-empty-state__title--chat">{title}</h2>
      <p className="workspace-empty-state__copy workspace-empty-state__copy--chat">{copy}</p>
      <div className="workspace-empty-state__chips" aria-label="What this project keeps">
        {chips.map((chip) => (
          <span className="workspace-empty-chip" key={chip}>{chip}</span>
        ))}
      </div>
      <button
        className="workspace-empty-state__action"
        onClick={action.onClick}
        type="button"
      >
        <ActionIcon aria-hidden="true" size={15} strokeWidth={2} />
        <span>{action.label}</span>
      </button>
    </div>
  );
}

function recordValue(value: unknown): Record<string, unknown> | null {
  return typeof value === "object" && value !== null && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : null;
}

function stringList(value: unknown): string[] {
  return Array.isArray(value)
    ? value.map((item) => String(item ?? "").trim()).filter(Boolean)
    : [];
}

function memoryTraceFromAnnotations(annotations?: Record<string, unknown>[]): Record<string, unknown> | null {
  if (!Array.isArray(annotations)) {
    return null;
  }
  for (const annotation of annotations) {
    const direct = recordValue(annotation);
    if (!direct) {
      continue;
    }
    if (direct.schema === "forge_memory_trace_v1") {
      return direct;
    }
    const nested = recordValue(direct.memory_trace);
    if (nested) {
      return nested;
    }
  }
  return null;
}

function traceHasMemorySignal(trace: Record<string, unknown> | null): boolean {
  if (!trace) {
    return false;
  }
  const error = recordValue(trace.memory_context_error);
  return (
    Boolean(error) ||
    stringList(trace.included_durable_memory_ids).length > 0 ||
    stringList(trace.included_summary_ids).length > 0 ||
    stringList(trace.included_note_ids).length > 0 ||
    stringList(trace.included_recent_message_ids).length > 0 ||
    stringList(trace.included_instruction_blocks).length > 0 ||
    (Array.isArray(trace.excluded_candidates) && trace.excluded_candidates.length > 0)
  );
}

function MemoryUsedChip({ trace }: { trace: Record<string, unknown> | null }) {
  if (!traceHasMemorySignal(trace)) {
    return null;
  }
  const scope = String(trace?.selected_memory_scope ?? "current_session");
  const durableCount = stringList(trace?.included_durable_memory_ids).length;
  const summaryCount = stringList(trace?.included_summary_ids).length;
  const noteCount = stringList(trace?.included_note_ids).length;
  const recentCount = stringList(trace?.included_recent_message_ids).length;
  const excluded = Array.isArray(trace?.excluded_candidates)
    ? trace?.excluded_candidates.length
    : 0;
  const error = recordValue(trace?.memory_context_error);
  const instructionBlocks = new Set(stringList(trace?.included_instruction_blocks));
  const tokenBudget = recordValue(trace?.token_budget);
  const memoryTokens = tokenBudget ? Number(tokenBudget.memory_tokens_used ?? 0) : 0;
  const summaryTokens = tokenBudget ? Number(tokenBudget.summary_tokens_used ?? 0) : 0;
  const hasMemoryRecords = durableCount > 0 || summaryCount > 0 || noteCount > 0 || recentCount > 0;
  const summaryLabel = error ? "Context warning" : hasMemoryRecords ? "Memory context" : "Context trace";

  return (
    <details className="workspace-memory-chip">
      <summary>{summaryLabel}</summary>
      <div className="workspace-memory-chip__popover">
        <span className="workspace-memory-chip__title">Context trace</span>
        <span>Scope selected: {scope.replace(/_/g, " ")}</span>
        <span>Records included: {durableCount} memories, {summaryCount} summaries, {noteCount} saved notes, {recentCount} recent messages.</span>
        <span>Instructions included: workspace {instructionBlocks.has("workspace_instructions") ? "yes" : "no"}, project {instructionBlocks.has("project_instructions") ? "yes" : "no"}.</span>
        <span>Records excluded: {excluded}</span>
        {error ? <span>Memory resolver: {String(error.type ?? "error")} {String(error.message ?? "").trim()}</span> : null}
        <span>Token budget used: memory {Number.isFinite(memoryTokens) ? memoryTokens : 0}, summaries {Number.isFinite(summaryTokens) ? summaryTokens : 0}.</span>
      </div>
    </details>
  );
}

export function MessageStream({
  displayRecords,
  focusedIndex,
  getSavedChatMemoryNotesForMessage,
  hasModelSelection,
  hasProject,
  isFocusedMode,
  isGenerating,
  messageRefs,
  messagesEndRef,
  needsProviderSetup,
  onOpenFiles,
  onOpenModels,
  onOpenProjects,
  onClearSaved,
  onDeleteSaved,
  onIrbAction,
  onForkThread,
  onProposalApproved,
  onRedo,
  onSave,
  onSubmitFollowUp,
  onUpdateSaved,
  readingMessageId = null,
  onReadAloud,
  onStopReading,
  scrollContainerRef,
  sessionId = null,
  sessionTitle = null,
  showFollowUpPrompt,
  showGovernedProgress,
  showIrb,
  showReasoning,
  showTokenUsage,
  showToolDetails,
  thinkingDisplay,
}: MessageStreamProps) {
  const [contextMenu, setContextMenu] = useState<TranscriptContextMenuState | null>(null);
  const [fullscreenRecord, setFullscreenRecord] = useState<DisplayRecord | null>(null);

  const redoTargetId = useMemo(() => {
    if (displayRecords.length === 0) return null;
    let lastUserIndex = -1;
    for (let i = displayRecords.length - 1; i >= 0; i--) {
      if (displayRecords[i].message.role === "user") {
        lastUserIndex = i;
        break;
      }
    }
    if (lastUserIndex === -1) return null;

    let lastAssistantIndexAfterUser = -1;
    for (let i = displayRecords.length - 1; i > lastUserIndex; i--) {
      if (displayRecords[i].message.role === "assistant") {
        lastAssistantIndexAfterUser = i;
        break;
      }
    }

    if (lastAssistantIndexAfterUser !== -1) {
      return displayRecords[lastAssistantIndexAfterUser].id;
    }
    return displayRecords[lastUserIndex].id;
  }, [displayRecords]);

  useEffect(() => {
    if (!contextMenu) {
      return;
    }
    const close = () => setContextMenu(null);
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setContextMenu(null);
      }
    };
    window.addEventListener("click", close);
    window.addEventListener("scroll", close, true);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("click", close);
      window.removeEventListener("scroll", close, true);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [contextMenu]);

  const openContextMenu = useCallback(
    (event: ReactMouseEvent, messageId: string | null = null) => {
      // Keep native browser menu on form fields and selected text when user may want system copy.
      const target = event.target;
      if (target instanceof HTMLElement) {
        const tag = target.tagName;
        if (
          target.isContentEditable ||
          tag === "INPUT" ||
          tag === "TEXTAREA" ||
          tag === "SELECT" ||
          target.closest("a, button, [role='menuitem'], [data-no-chat-context-menu]")
        ) {
          return;
        }
      }
      event.preventDefault();
      event.stopPropagation();
      const padding = 8;
      const menuWidth = 200;
      const menuHeight = 96;
      const x = Math.min(event.clientX, window.innerWidth - menuWidth - padding);
      const y = Math.min(event.clientY, window.innerHeight - menuHeight - padding);
      setContextMenu({
        x: Math.max(padding, x),
        y: Math.max(padding, y),
        messageId,
      });
    },
    [],
  );

  const handleCopyChat = useCallback(async () => {
    setContextMenu(null);
    if (displayRecords.length === 0) {
      toast.info("No messages in this session to copy.");
      return;
    }
    try {
      const markdown = formatSessionChatMarkdown(displayRecords, {
        sessionId,
        sessionTitle,
        productName: "Fora",
      });
      await copyTextToClipboard(markdown);
      toast.success("Chat copied — paste into ChatGPT or any AI.");
    } catch {
      toast.error("Could not copy chat to clipboard.");
    }
  }, [displayRecords, sessionId, sessionTitle]);

  const handleCopyMessage = useCallback(async () => {
    const messageId = contextMenu?.messageId;
    setContextMenu(null);
    if (!messageId) {
      return;
    }
    const record = displayRecords.find((item) => item.id === messageId);
    if (!record) {
      toast.info("Message not found.");
      return;
    }
    try {
      const markdown = formatSingleMessageMarkdown(record);
      if (!markdown.trim()) {
        toast.info("That message has no copyable text.");
        return;
      }
      await copyTextToClipboard(markdown);
      toast.success("Message copied.");
    } catch {
      toast.error("Could not copy message to clipboard.");
    }
  }, [contextMenu?.messageId, displayRecords]);

  return (
    <section
      aria-label="Chat transcript"
      className="workspace-transcript"
      data-keyboard-scroll="true"
      onContextMenu={(event) => openContextMenu(event, null)}
      ref={scrollContainerRef}
      tabIndex={0}
    >
      {displayRecords.length > 0 ? (
        <div className="workspace-message-list">
          {displayRecords.map((record, index) => {
            const isFocused = isFocusedMode && focusedIndex === index;
            const isDimmed = isFocusedMode && focusedIndex !== null && focusedIndex !== index;
            const messageTokens = showTokenUsage
              ? getMessageTokenUsageOrZero(record.message, record.parts)
              : null;
            return (
              <div
                ref={(el) => {
                  messageRefs.current[index] = el;
                }}
                className={`workspace-message-card ${getMessageRoleClassName(record.message)}${isFocused ? " workspace-message-card--focused" : ""}`}
                style={{ opacity: isDimmed ? 0.3 : 1 }}
                key={record.id}
                onContextMenu={(event) => openContextMenu(event, record.id)}
              >
                <div className="workspace-message-card__meta">
                  <span className="workspace-message-card__author">
                    {getMessageRoleLabel(record)}
                  </span>
                  <span className="workspace-message-card__meta-actions">
                    <span className="workspace-message-card__time">
                      {formatDisplayTime(record.createdAtMs)}
                    </span>
                    {onReadAloud && record.message.role === "assistant" ? (
                      readingMessageId === record.id ? (
                        <button
                          aria-label="Stop reading this message aloud"
                          className="workspace-message-card__thread-btn workspace-message-card__thread-btn--active"
                          onClick={() => onStopReading?.()}
                          title="Stop reading this message aloud"
                          type="button"
                        >
                          <Square aria-hidden="true" size={14} strokeWidth={2} />
                        </button>
                      ) : (
                        <button
                          aria-label="Read this message aloud"
                          className="workspace-message-card__thread-btn"
                          onClick={() => onReadAloud(record)}
                          title="Read this message aloud"
                          type="button"
                        >
                          <Volume2 aria-hidden="true" size={14} strokeWidth={2} />
                        </button>
                      )
                    ) : null}
                    <button
                      aria-label="View message in full screen"
                      className="workspace-message-card__thread-btn"
                      onClick={() => setFullscreenRecord(record)}
                      title="View message in full screen"
                      type="button"
                    >
                      <Maximize2 aria-hidden="true" size={14} strokeWidth={2} />
                    </button>
                    <button
                      aria-label="Continue from this message in a new session"
                      className="workspace-message-card__thread-btn"
                      onClick={() => onForkThread(record.id)}
                      title="Continue from this message in a new session"
                      type="button"
                    >
                      <ArrowUpRight aria-hidden="true" size={14} strokeWidth={2} />
                    </button>
                  </span>
                </div>
                <MessageRenderer
                  message={record.message}
                  parts={record.parts}
                  defaultIrbExpanded
                  annotations={filterTranscriptAnnotations(record.annotations, { showIrb })}
                  showReasoning={showReasoning}
                  thinkingDisplay={thinkingDisplay}
                  showTokenUsage={showTokenUsage}
                  showToolDetails={showToolDetails}
                  showGovernedProgress={showGovernedProgress}
                  onIrbAction={onIrbAction}
                  onProposalApproved={onProposalApproved}
                />
                {messageTokens ? (
                  <div
                    className="workspace-message-tokens"
                    aria-label="Message token usage"
                    title="Input and output tokens for this message"
                  >
                    <span className="workspace-message-tokens__label">Tokens</span>
                    <span className="workspace-token-usage workspace-token-usage--message">
                      <span className="workspace-token-usage__part">
                        <span className="workspace-token-usage__value">
                          {messageTokens.input.toLocaleString()}
                        </span>
                        <span className="workspace-token-usage__unit">in</span>
                      </span>
                      <span className="workspace-token-usage__sep" aria-hidden="true">
                        ·
                      </span>
                      <span className="workspace-token-usage__part">
                        <span className="workspace-token-usage__value">
                          {messageTokens.output.toLocaleString()}
                        </span>
                        <span className="workspace-token-usage__unit">out</span>
                      </span>
                    </span>
                  </div>
                ) : null}
                {record.message.role === "assistant" ? (
                  <MemoryUsedChip trace={memoryTraceFromAnnotations(record.annotations)} />
                ) : null}
                {showFollowUpPrompt && record.message.role === "assistant" && !isGenerating && (
                  <div className="workspace-message-card__followup">
                    <FollowUpBar
                      messageId={record.id}
                      savedChatMemoryNotes={getSavedChatMemoryNotesForMessage(record.id)}
                      onClearSaved={onClearSaved}
                      onDeleteSaved={onDeleteSaved}
                      onSave={onSave}
                      onSubmit={onSubmitFollowUp}
                      onUpdateSaved={onUpdateSaved}
                    />
                  </div>
                )}
                {onRedo && record.id === redoTargetId && !isGenerating ? (
                  <div className="workspace-message-card__actions">
                    <button
                      aria-label="Redo last message"
                      className="workspace-message-redo-btn"
                      onClick={onRedo}
                      title="Redo last message"
                      type="button"
                    >
                      <RotateCcw aria-hidden="true" size={12} strokeWidth={2} />
                      <span>Redo</span>
                    </button>
                  </div>
                ) : null}
              </div>
            );
          })}
          <div ref={messagesEndRef} />
        </div>
      ) : !isGenerating ? (
        <EmptyTranscriptState
          hasModelSelection={hasModelSelection}
          hasProject={hasProject}
          needsProviderSetup={needsProviderSetup}
          onOpenFiles={onOpenFiles}
          onOpenModels={onOpenModels}
          onOpenProjects={onOpenProjects}
        />
      ) : null}

      {fullscreenRecord && (
        <CenteredOverlay
          open={Boolean(fullscreenRecord)}
          onClose={() => setFullscreenRecord(null)}
          title={`${getMessageRoleLabel(fullscreenRecord)} · Full Screen`}
          size="wide"
          scrollBody
        >
          <div className="workspace-message-fullscreen-content">
            <MessageRenderer
              message={fullscreenRecord.message}
              parts={fullscreenRecord.parts}
              defaultIrbExpanded
              annotations={filterTranscriptAnnotations(fullscreenRecord.annotations, { showIrb })}
              showReasoning={showReasoning}
              thinkingDisplay={thinkingDisplay}
              showTokenUsage={showTokenUsage}
              showToolDetails={showToolDetails}
              showGovernedProgress={showGovernedProgress}
              onIrbAction={onIrbAction}
              onProposalApproved={onProposalApproved}
            />
          </div>
        </CenteredOverlay>
      )}

      {contextMenu ? (
        <div
          className="context-menu workspace-transcript-context-menu"
          role="menu"
          style={{ left: contextMenu.x, top: contextMenu.y }}
          onClick={(event) => event.stopPropagation()}
          onContextMenu={(event) => event.preventDefault()}
        >
          <button
            className="context-menu-item"
            onClick={() => {
              void handleCopyChat();
            }}
            role="menuitem"
            type="button"
          >
            Copy chat
          </button>
          {contextMenu.messageId ? (
            <button
              className="context-menu-item"
              onClick={() => {
                void handleCopyMessage();
              }}
              role="menuitem"
              type="button"
            >
              Copy message
            </button>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}
