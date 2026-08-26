"use client";

import { useMemo, useState } from "react";

import { useForgeRuntimeMode } from "@/hooks/useForgeRuntimeMode";
import { postSessionReport } from "@/lib/api";
import { toast } from "@/lib/toast";
import { QueryBar } from "./QueryBar";
import { PermissionDialog } from "./PermissionDialog";
import { DrawModal } from "./chat/DrawModal";
import { IrbChipStrip } from "./chat/IrbChipStrip";
import { MessageStream } from "./chat/MessageStream";
import { NonstopRunPanel } from "./chat/NonstopRunPanel";
import { ProviderSetupDialog } from "./chat/ProviderSetupDialog";
import { SessionFeedbackComposer } from "./chat/SessionFeedbackComposer";
import { SessionHeadingBar } from "./chat/SessionHeadingBar";
import {
  collectSessionIrbs,
  type SessionIrbChip,
} from "./chat/sessionChrome";
import {
  copyTextToClipboard,
  formatSessionChatMarkdown,
  formatTokenCount,
  getMessageTokenUsage,
  sumTokenUsage,
  type AccessScope,
  type AgentChatPanelProps,
  type CapabilityFlag,
  type MemoryScope,
} from "./chat/agentChatHelpers";
import { useAgentChatController } from "./chat/useAgentChatController";
import { ForgeIrbInline } from "./irb/ForgeIrbInline";
import { OverviewOverlay } from "./OverviewOverlay";
import { normalizeLetterRuntime } from "./work/letterRuntime";
import { WorkViewOverlay } from "./work/WorkViewOverlay";

export function AgentChatPanel(props: AgentChatPanelProps) {
  const chat = useAgentChatController(props);
  const runtimeMode = useForgeRuntimeMode();
  const isDevSession = runtimeMode === "dev";
  const sessionIrbs = collectSessionIrbs(chat.displayRecords);
  const [overviewChip, setOverviewChip] = useState<SessionIrbChip | null>(null);
  const [workOpen, setWorkOpen] = useState(false);
  const [workPane, setWorkPane] = useState<"tree" | "usage">("tree");
  const [feedbackOpen, setFeedbackOpen] = useState(false);
  const [feedbackSubmitting, setFeedbackSubmitting] = useState(false);

  const sessionTokenUsage = useMemo(() => {
    if (!chat.showTokenUsage) {
      return null;
    }
    return sumTokenUsage(
      chat.displayRecords.map((record) => getMessageTokenUsage(record.message, record.parts)),
    );
  }, [chat.displayRecords, chat.showTokenUsage]);

  const handleOpenProjects = () => {
    chat.openProjectsPanel();
    if (props.isSidebarVisible === false) {
      props.onToggleSidebar?.();
    }
  };

  const handleOpenModels = () => {
    chat.openModelsPanel();
    if (props.isContextVisible === false) {
      props.onToggleContext?.();
    }
  };

  const handleOpenFiles = () => {
    chat.openFilesPanel();
    if (props.isContextVisible === false) {
      props.onToggleContext?.();
    }
  };

  const sessionTranscript = (includeTools: boolean) =>
    formatSessionChatMarkdown(chat.displayRecords, {
      sessionId: chat.opencode.session?.id ?? null,
      sessionTitle: chat.opencode.session?.title ?? null,
      productName: "Fora",
      includeTools,
    });

  const handleExport = () => {
    if (chat.displayRecords.length === 0) {
      toast.info("No messages in this session to copy.");
      return;
    }
    void copyTextToClipboard(sessionTranscript(false))
      .then(() => {
        toast.success("Chat copied — paste anywhere.");
      })
      .catch(() => {
        toast.error("Could not copy chat to clipboard.");
      });
  };

  const handleFeedback = () => {
    const markdown = sessionTranscript(true);
    setFeedbackOpen(true);
    void copyTextToClipboard(markdown)
      .then(() => {
        toast.success("Session copied. Add a note and submit.");
      })
      .catch(() => {
        toast.error("Could not copy session to clipboard.");
      });
  };

  const handleFeedbackSubmit = (note: string) => {
    if (feedbackSubmitting) {
      return;
    }
    setFeedbackSubmitting(true);
    void postSessionReport({
      note,
      session_id: chat.opencode.session?.id ?? null,
      session_title: chat.opencode.session?.title ?? null,
      project_id: chat.currentProjectId ?? null,
      transcript: sessionTranscript(true),
    })
      .then((result) => {
        setFeedbackOpen(false);
        toast.success(`Saved ${result.relative_path}`);
      })
      .catch(() => {
        toast.error("Could not save the feedback report.");
      })
      .finally(() => {
        setFeedbackSubmitting(false);
      });
  };

  const handleScrollToChip = (chip: SessionIrbChip) => {
    setOverviewChip(null);
    const root = chat.scrollContainerRef.current;
    const escaped = typeof CSS !== "undefined" && typeof CSS.escape === "function"
      ? CSS.escape(chip.irbId)
      : chip.irbId.replace(/\\/g, "\\\\").replace(/"/g, '\\"');
    const node = root?.querySelector(`[data-irb-id="${escaped}"]`);
    if (node instanceof HTMLElement) {
      node.scrollIntoView({ behavior: "smooth", block: "center" });
      node.classList.add("irb-inline--flash");
      window.setTimeout(() => node.classList.remove("irb-inline--flash"), 1200);
      return;
    }
    toast.error("That IRB is not in the transcript");
  };

  const tokenStrip = chat.showTokenUsage ? (
    <div className="workspace-session-tokens" aria-label="Session token usage">
      <div className="workspace-session-tokens__inner">
        <span className="workspace-session-tokens__label">Session tokens</span>
        <span className="workspace-token-usage workspace-token-usage--session">
          <span className="workspace-token-usage__part">
            <span className="workspace-token-usage__value">
              {formatTokenCount(sessionTokenUsage?.input ?? 0)}
            </span>
            <span className="workspace-token-usage__unit">in</span>
          </span>
          <span className="workspace-token-usage__sep" aria-hidden="true">
            ·
          </span>
          <span className="workspace-token-usage__part">
            <span className="workspace-token-usage__value">
              {formatTokenCount(sessionTokenUsage?.output ?? 0)}
            </span>
            <span className="workspace-token-usage__unit">out</span>
          </span>
        </span>
      </div>
    </div>
  ) : null;

  const sharedQueryProps = {
    enableOpenCodeAutocomplete: chat.opencode.connected,
    mode: chat.workMode,
    model: chat.currentChatModel,
    thinking: chat.opencode.currentVariant || "medium",
    controlPolicy: chat.activeControlPolicy,
    continuationMode: chat.continuationMode,
    capabilitySelection: chat.capabilitySelection,
    taskationMode: chat.taskationMode,
    completeTimeoutSeconds: chat.completeTimeoutSeconds,
    completeTimeoutOptions: chat.COMPLETE_TIMEOUT_OPTIONS,
    autoCompactPercent: chat.autoCompactPercent,
    autoCompactPercentOptions: chat.AUTO_COMPACT_PERCENT_OPTIONS,
    dontStop: chat.dontStop,
    selfRead: chat.selfRead,
    creatorContext: chat.creatorContext,
    ultimateLocked: chat.ultimateAccess,
    maxToolHops: chat.maxToolHops,
    maxPulses: chat.maxPulses,
    maxNodes: chat.maxNodes,
    maxToolHopsOptions: chat.MAX_TOOL_HOPS_OPTIONS,
    maxPulsesOptions: chat.MAX_PULSES_OPTIONS,
    maxNodesOptions: chat.MAX_NODES_OPTIONS,
    modelOptions: chat.modelOptions,
    modelAvailability: chat.modelAvailability,
    thinkingOptions: chat.thinkingOptions,
    controlPolicyOptions: chat.CONTROL_POLICY_OPTIONS,
    continuationModeOptions: chat.CONTINUATION_MODE_OPTIONS,
    capabilitySelectionOptions: chat.CAPABILITY_SELECTION_OPTIONS,
    taskationModeOptions: chat.TASKATION_MODE_OPTIONS,
    accessScope: chat.accessScope,
    memoryScope: chat.memoryScope,
    accessScopeOptions: chat.ACCESS_SCOPE_OPTIONS,
    memoryScopeOptions: chat.MEMORY_SCOPE_OPTIONS,
    onChangeMode: chat.handleWorkModeChange,
    onChangeModel: chat.handleModelChange,
    onChangeThinking: chat.setCurrentVariant,
    onChangeControlPolicy: (mode: string) => void chat.handleControlPolicyChange(mode),
    onChangeContinuationMode: (mode: string) => void chat.handleContinuationModeChange(mode),
    onChangeTaskationMode: chat.handleTaskationModeChange,
    onChangeCompleteTimeoutSeconds: (seconds: number) => void chat.handleCompleteTimeoutChange(seconds),
    onChangeAutoCompactPercent: (percent: number) => void chat.handleAutoCompactPercentChange(percent),
    onChangeDontStop: (enabled: boolean) => void chat.handleDontStopChange(enabled),
    onChangeSelfRead: (enabled: boolean) => void chat.handleSelfReadChange(enabled),
    onChangeCreatorContext: (enabled: boolean) => void chat.handleCreatorContextChange(enabled),
    onChangeMaxToolHops: (hops: number) => void chat.handleMaxToolHopsChange(hops),
    onChangeMaxPulses: (pulses: number) => void chat.handleMaxPulsesChange(pulses),
    onChangeMaxNodes: (nodes: number) => void chat.handleMaxNodesChange(nodes),
    onChangeCapabilitySelection: (selection: string[]) => void chat.handleCapabilitySelectionChange(selection as CapabilityFlag[]),
    onChangeModelAvailability: (next: {
      parent: string[];
      child: string[];
      parent_specializations?: Record<string, string>;
      child_specializations?: Record<string, string>;
    }) =>
      void chat.handleModelAvailabilityChange({
        parent: next.parent,
        child: next.child,
        parent_specializations: next.parent_specializations ?? {},
        child_specializations: next.child_specializations ?? {},
      }),
    onChangeAccessScope: (scope: string) => chat.setAccessScope(scope as AccessScope),
    onChangeMemoryScope: (scope: string) => chat.handleMemoryScopeChange(scope as MemoryScope),
    onOpenViews: chat.openViewsOverlay,
    onCycleAgent: chat.cycleAgent,
    projectId: chat.currentProjectId,
    submitDisabled: !chat.workspaceReady,
    onSubmit: (value: string) => void chat.handleSubmit(value),
    searchFiles: chat.opencode.connected ? chat.searchFiles : undefined,
    workspaceReady: chat.workspaceReady,
    activeIrb: chat.visibleIrb,
    onIrbAction: chat.handleIrbAction,
  };

  if (chat.overlayMode) {
    return (
      <div className="bg-transparent border-none p-0">
        {chat.activeError && (
          <div className="text-[11px] text-[var(--app-error)] mb-1.5 px-1">{chat.activeError}</div>
        )}
        <QueryBar
          {...sharedQueryProps}
          inputId="workspace-overlay-query-input"
        />
        {chat.isGenerating && (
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

  return (
    <div className="workspace-chat-shell">
      <PermissionDialog />

      {chat.showProviderSetupDialog && (
        <ProviderSetupDialog
          onDismiss={() => chat.setProviderDialogDismissed(true)}
          onOpenSettings={() => {
            chat.openSettingsTab();
            chat.setProviderDialogDismissed(true);
          }}
        />
      )}

      <div className={`workspace-chat-frame${isDevSession ? " workspace-chat-frame--dev-session" : ""}${chat.showTokenUsage && !isDevSession ? " workspace-chat-frame--with-session-tokens" : ""}`}>
        {isDevSession ? (
          <>
            <SessionHeadingBar
              title={chat.opencode.session?.title || ""}
              onExport={handleExport}
              onFeedback={handleFeedback}
              onViewWork={() => {
                setWorkPane("tree");
                setWorkOpen(true);
              }}
              onTokenUsage={() => {
                setWorkPane("usage");
                setWorkOpen(true);
              }}
              onTitleCommit={(next) => {
                const id = chat.opencode.session?.id;
                if (id) void chat.updateSessionTitle?.(id, next);
              }}
            />
            {feedbackOpen ? (
              <SessionFeedbackComposer
                submitting={feedbackSubmitting}
                onCancel={() => setFeedbackOpen(false)}
                onSubmit={handleFeedbackSubmit}
              />
            ) : null}
            {tokenStrip}
          </>
        ) : tokenStrip}

        <MessageStream
          displayRecords={chat.displayRecords}
          focusedIndex={chat.focusedIndex}
          getSavedChatMemoryNotesForMessage={chat.getSavedChatMemoryNotesForMessage}
          hasModelSelection={Boolean(chat.currentChatModel)}
          hasProject={Boolean(chat.currentProjectId)}
          isFocusedMode={chat.isFocusedMode}
          isGenerating={chat.isGenerating}
          messageRefs={chat.messageRefs}
          messagesEndRef={chat.messagesEndRef}
          needsProviderSetup={chat.opencode.needsProviderSetup}
          onOpenFiles={handleOpenFiles}
          onOpenModels={handleOpenModels}
          onOpenProjects={handleOpenProjects}
          onClearSaved={(messageId) => void chat.handleClearFollowUpMemory(messageId)}
          onDeleteSaved={(messageId, index) => void chat.handleDeleteFollowUpMemory(messageId, index)}
          onForkThread={(messageId) => void chat.handleForkThread(messageId)}
          onIrbAction={chat.handleIrbAction}
          onProposalApproved={chat.handleProposalApproved}
          onRedo={() => void chat.handleRedo()}
          onSave={(messageId, text) => void chat.handleSaveFollowUpMemory(messageId, text)}
          onSubmitFollowUp={(messageId, text) => void chat.handleSubmit(text, { followUpMessageId: messageId })}
          onUpdateSaved={(messageId, noteId, text) => void chat.handleUpdateFollowUpMemory(messageId, noteId, text)}
          scrollContainerRef={chat.scrollContainerRef}
          sessionId={chat.opencode.session?.id ?? null}
          sessionTitle={chat.opencode.session?.title ?? null}
          showFollowUpPrompt={chat.showFollowUpPrompt}
          showGovernedProgress={chat.showGovernedProgress}
          showIrb={chat.showIrbSurface}
          showReasoning={chat.showReasoning}
          showTokenUsage={chat.showTokenUsage}
          showToolDetails={chat.showToolDetails}
          thinkingDisplay={chat.thinkingDisplay}
        />

        {isDevSession && chat.showIrbSurface && sessionIrbs.length > 0 ? (
          <IrbChipStrip
            chips={sessionIrbs}
            onOpenOverview={(chip) => setOverviewChip(chip)}
            onScrollTo={handleScrollToChip}
          />
        ) : null}

        <div className="workspace-chat-dock">
          {chat.isGenerating && (
            <div className="workspace-chat-dock__meta">
              <div className="workspace-chat-live workspace-chat-live--busy" aria-live="polite">
                <span className="workspace-chat-live__signal" aria-hidden="true">
                  <span className="workspace-chat-live__dot workspace-chat-live__dot--one" />
                  <span className="workspace-chat-live__dot workspace-chat-live__dot--two" />
                  <span className="workspace-chat-live__dot workspace-chat-live__dot--three" />
                </span>
                <div className="workspace-chat-live__copy">
                  <span className="workspace-chat-live__heading">Generating</span>
                  <span className="workspace-chat-live__detail">{chat.generatingDetail}</span>
                </div>
                {chat.isGenerating && (
                  <button
                    type="button"
                    className="workspace-chat-live__abort"
                    title="Stop generating (Esc)"
                    onClick={() => {
                      chat.abortGeneration();
                    }}
                  >
                    Stop
                  </button>
                )}
              </div>
            </div>
          )}

          {chat.alerts.length > 0 && (
            <div className="workspace-command-deck__alerts">
              {chat.alerts.map((alert) => (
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

          <NonstopRunPanel
            busyAction={chat.nonstopBusyAction}
            controls={chat.nonstopControls}
            error={chat.nonstopError}
            modeActive={chat.continuationMode === "nonstop"}
            onControl={chat.handleNonstopControl}
            onOpenResource={chat.handleOpenNonstopResource}
            onRefresh={() => {
              void chat.refreshNonstopRun();
            }}
            run={chat.nonstopRun}
          />

          <div className="workspace-command-deck__composer">
            <QueryBar
              {...sharedQueryProps}
              inputId="workspace-query-input"
              onDraw={chat.openDrawModal}
              submitLabel={chat.continuationMode === "nonstop" ? "Start Nonstop" : "Send query"}
              showModeTabs={true}
            />
          </div>
        </div>
      </div>

      {overviewChip ? (
        <OverviewOverlay
          open
          title={overviewChip.label}
          subtitle={overviewChip.canvas.title}
          onClose={() => setOverviewChip(null)}
        >
          <ForgeIrbInline canvas={overviewChip.canvas} defaultExpanded onAction={chat.handleIrbAction} />
        </OverviewOverlay>
      ) : null}

      {workOpen ? (
        <WorkViewOverlay
          open
          initialPane={workPane}
          onClose={() => setWorkOpen(false)}
          onRefresh={chat.refreshLetterRuntime}
          isStreaming={chat.isGenerating}
          runtime={chat.letterRuntime ?? normalizeLetterRuntime(null)}
        />
      ) : null}

      {chat.showDrawModal && (
        <DrawModal
          onClose={chat.closeDrawModal}
          drawTarget={chat.workspaceDraw.drawTarget}
          drawModalRef={chat.workspaceDraw.drawModalRef}
          drawCloseButtonRef={chat.workspaceDraw.drawCloseButtonRef}
          drawCanvasRef={chat.workspaceDraw.drawCanvasRef}
          clearDrawCanvas={chat.workspaceDraw.clearDrawCanvas}
          attachDrawToQuery={chat.workspaceDraw.attachDrawToQuery}
          saveDrawToFiles={chat.workspaceDraw.saveDrawToFiles}
          drawingRef={chat.workspaceDraw.drawingRef}
          drawLastPointRef={chat.workspaceDraw.drawLastPointRef}
          drawStartPointRef={chat.workspaceDraw.drawStartPointRef}
          snapshotRef={chat.workspaceDraw.snapshotRef}
          drawLine={chat.workspaceDraw.drawLine}
          tabs={chat.workspaceDraw.tabs}
          visibleTabs={chat.workspaceDraw.visibleTabs}
          activeTabId={chat.workspaceDraw.activeTabId}
          onSelectTab={chat.workspaceDraw.selectTab}
          onAddTab={chat.workspaceDraw.addTab}
          onCloseTab={chat.workspaceDraw.closeTab}
          onTogglePinTab={chat.workspaceDraw.togglePinTab}
          onRenameTab={chat.workspaceDraw.renameTab}
          onToggleSelectTab={chat.workspaceDraw.toggleSelectTab}
          onCommitShape={chat.workspaceDraw.commitShape}
          onUndo={chat.workspaceDraw.handleUndo}
          onRedo={chat.workspaceDraw.handleRedo}
          filter={chat.workspaceDraw.filter}
          onFilterProject={chat.workspaceDraw.setFilterProject}
          onFilterFocus={chat.workspaceDraw.setFilterFocus}
          onFilterSession={chat.workspaceDraw.setFilterSession}
          projects={chat.workspaceDraw.projects}
          focuses={chat.workspaceDraw.focuses}
          sessions={chat.workspaceDraw.sessions}
          activeTool={chat.workspaceDraw.activeTool}
          setActiveTool={chat.workspaceDraw.setActiveTool}
          strokeColor={chat.workspaceDraw.strokeColor}
          setStrokeColor={chat.workspaceDraw.setStrokeColor}
          strokeWidth={chat.workspaceDraw.strokeWidth}
          setStrokeWidth={chat.workspaceDraw.setStrokeWidth}
          historyIndex={chat.workspaceDraw.historyIndex}
        />
      )}
    </div>
  );
}
