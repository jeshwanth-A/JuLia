"use client";

import { useMemo } from "react";

import { QueryBar } from "./QueryBar";
import { PermissionDialog } from "./PermissionDialog";
import { DrawModal } from "./chat/DrawModal";
import { MessageStream } from "./chat/MessageStream";
import { NonstopRunPanel } from "./chat/NonstopRunPanel";
import { ProviderSetupDialog } from "./chat/ProviderSetupDialog";
import {
  formatTokenCount,
  getMessageTokenUsage,
  sumTokenUsage,
  type AccessScope,
  type AgentChatPanelProps,
  type CapabilityFlag,
  type MemoryScope,
} from "./chat/agentChatHelpers";
import { useAgentChatController } from "./chat/useAgentChatController";

export function AgentChatPanel(props: AgentChatPanelProps) {
  const chat = useAgentChatController(props);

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

  const sharedQueryProps = {
    enableOpenCodeAutocomplete: chat.opencode.connected,
    mode: chat.workMode,
    model: chat.currentChatModel,
    thinking: chat.opencode.currentVariant || "medium",
    controlPolicy: chat.activeControlPolicy,
    continuationMode: chat.continuationMode,
    capabilitySelection: chat.capabilitySelection,
    taskationMode: chat.taskationMode,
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
    onChangeCapabilitySelection: (selection: string[]) => void chat.handleCapabilitySelectionChange(selection as CapabilityFlag[]),
    onChangeModelAvailability: (next: { parent: string[]; child: string[] }) =>
      void chat.handleModelAvailabilityChange(next),
    onChangeAccessScope: (scope: string) => chat.setAccessScope(scope as AccessScope),
    onChangeMemoryScope: (scope: string) => chat.handleMemoryScopeChange(scope as MemoryScope),
    onOpenViews: chat.openViewsOverlay,
    onCycleAgent: chat.cycleAgent,
    projectId: chat.currentProjectId,
    submitDisabled: chat.isGenerating,
    onSubmit: (value: string) => void chat.handleSubmit(value),
    searchFiles: chat.opencode.connected ? chat.searchFiles : undefined,
    workspaceReady: chat.workspaceReady,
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

      <div className={`workspace-chat-frame${chat.showTokenUsage ? " workspace-chat-frame--with-session-tokens" : ""}`}>
        {chat.showTokenUsage ? (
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
        ) : null}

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
          drawLine={chat.workspaceDraw.drawLine}
        />
      )}
    </div>
  );
}
