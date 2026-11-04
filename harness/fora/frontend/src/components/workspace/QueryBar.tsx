"use client";

import { useState } from "react";

import { CenteredOverlay } from "@/components/workspace/CenteredOverlay";
import { AttachmentManager } from "@/components/workspace/queryBar/AttachmentManager";
import { FileReferenceMenu } from "@/components/workspace/queryBar/FileReferenceMenu";
import { QueryOptionsPanel } from "@/components/workspace/queryBar/QueryOptionsPanel";
import { SlashCommandMenu } from "@/components/workspace/queryBar/SlashCommandMenu";
import type { QueryBarProps } from "@/components/workspace/queryBar/queryBarTypes";
import { useQueryBarController } from "@/components/workspace/queryBar/useQueryBarController";

export function QueryBar(props: QueryBarProps) {
  const query = useQueryBarController(props);
  const [optionsOpen, setOptionsOpen] = useState(false);

  const suggestionProps = {
    suggestions: query.suggestions,
    selectedIndex: query.selectedIndex,
    activeKey: query.activeSuggestion?.key,
    onSelect: query.applySuggestion,
    onHover: query.setSelectedIndex,
  };

  // IRB only lives in the assistant message stream — never docked on the query bar.
  return (
    <div className={`query-shell${query.shellExpanded ? " query-shell--expanded" : ""}`}>
      <AttachmentManager
        attachedReferences={query.attachedReferences}
        disabled={query.disabled}
        fileInputRef={query.fileInputRef}
        handleCursorUpdate={query.handleCursorUpdate}
        handleDragLeave={query.handleDragLeave}
        handleDragOver={query.handleDragOver}
        handleDrop={query.handleDrop}
        handleFileSelect={query.handleFileSelect}
        handleKeyDown={query.handleKeyDown}
        handlePaste={query.handlePaste}
        handleTextChange={query.handleTextChange}
        inputId={query.inputId}
        isDragOver={query.isDragOver}
        isSlashSubmissionAllowed={query.isSlashSubmissionAllowed}
        onAttachAudio={query.attachAudioRecording}
        onDraw={query.onDraw}
        onOpenOptions={() => setOptionsOpen((current) => !current)}
        onRemoveReference={query.removeAttachedReference}
        onSubmit={() => {
          void query.submit();
        }}
        optionsOpen={optionsOpen}
        submitLabel={query.submitLabel}
        submitDisabled={query.submitDisabled}
        textareaRef={query.textareaRef}
        value={query.value}
        micRequestKey={query.micRequestKey}
        voiceRequestKey={query.voiceRequestKey}
        sttModel={query.sttModel}
        onTranscript={query.appendTranscript}
        model={query.model}
        modelOptions={query.modelOptions}
        defaultModelValue={query.defaultModelValue}
        defaultThinkingValue={query.defaultThinkingValue}
        favoriteModels={query.favoriteModels}
        thinkingValue={query.thinkingValue}
        visibleThinkingOptions={query.visibleThinkingOptions}
        thinkingDisabled={query.thinkingDisabled}
        modelOpenRequestKey={query.modelOpenRequestKey}
        thinkingOpenRequestKey={query.thinkingOpenRequestKey}
        onChangeModel={query.onChangeModel}
        onSetDefaultModel={query.onSetDefaultModel}
        onToggleFavoriteModel={query.onToggleFavoriteModel}
        onChangeThinking={query.onChangeThinking}
        onSetDefaultThinking={query.onSetDefaultThinking}
      />

      <CenteredOverlay
        onClose={() => setOptionsOpen(false)}
        open={optionsOpen}
        panelClassName="query-options-overlay"
        size="options"
        title="Options"
      >
        <QueryOptionsPanel
          inputId={query.inputId}
          controlPolicy={query.controlPolicy}
          controlPolicyOptions={query.controlPolicyOptions}
          continuationMode={query.continuationMode}
          continuationModeOptions={query.continuationModeOptions}
          taskationMode={query.taskationMode}
          taskationModeOptions={query.taskationModeOptions}
          completeTimeoutSeconds={query.completeTimeoutSeconds}
          completeTimeoutOptions={query.completeTimeoutOptions}
          autoCompactPercent={query.autoCompactPercent}
          autoCompactPercentOptions={query.autoCompactPercentOptions}
          dontStop={query.dontStop}
          selfRead={query.selfRead}
          creatorContext={query.creatorContext}
          voiceReply={query.voiceReply}
          sttModel={query.sttModel}
          sttModelOptions={query.sttModelOptions}
          ultimateLocked={query.ultimateLocked}
          maxToolHops={query.maxToolHops}
          maxPulses={query.maxPulses}
          maxNodes={query.maxNodes}
          maxToolHopsOptions={query.maxToolHopsOptions}
          maxPulsesOptions={query.maxPulsesOptions}
          maxNodesOptions={query.maxNodesOptions}
          accessScopeOptions={query.accessScopeOptions}
          memoryScopeOptions={query.memoryScopeOptions}
          capabilitySelection={query.capabilitySelection}
          capabilitySelectionOptions={query.capabilitySelectionOptions}
          accessScope={query.accessScope}
          memoryScope={query.memoryScope}
          modelOptions={query.modelOptions}
          modelAvailability={query.modelAvailability}
          keyboardShortcuts={query.keyboardShortcuts}
          onChangeControlPolicy={query.onChangeControlPolicy}
          onChangeContinuationMode={query.onChangeContinuationMode}
          onChangeTaskationMode={query.onChangeTaskationMode}
          onChangeCompleteTimeoutSeconds={query.onChangeCompleteTimeoutSeconds}
          onChangeAutoCompactPercent={query.onChangeAutoCompactPercent}
          onChangeDontStop={query.onChangeDontStop}
          onChangeSelfRead={query.onChangeSelfRead}
          onChangeCreatorContext={query.onChangeCreatorContext}
          onChangeVoiceReply={query.onChangeVoiceReply}
          onChangeSttModel={query.onChangeSttModel}
          onChangeMaxToolHops={query.onChangeMaxToolHops}
          onChangeMaxPulses={query.onChangeMaxPulses}
          onChangeMaxNodes={query.onChangeMaxNodes}
          onChangeAccessScope={query.onChangeAccessScope}
          onChangeMemoryScope={query.onChangeMemoryScope}
          onChangeCapabilitySelection={query.onChangeCapabilitySelection}
          onChangeModelAvailability={query.onChangeModelAvailability}
          onChangeKeyboardShortcut={query.setKeyboardShortcut}
          onResetKeyboardShortcuts={query.resetKeyboardShortcuts}
        />
      </CenteredOverlay>

      {query.showSuggestions && query.activeToken?.trigger === "/" ? (
        <SlashCommandMenu {...suggestionProps} />
      ) : null}

      {query.showSuggestions && query.activeToken && query.activeToken.trigger !== "/" ? (
        <FileReferenceMenu trigger={query.activeToken.trigger} {...suggestionProps} />
      ) : null}

      <div
        role={query.dropNotice?.tone === "error" ? "alert" : "status"}
        aria-live="polite"
        aria-atomic="true"
      >
        {query.dropNotice && (
          <p className={`query-drop-notice query-drop-notice--${query.dropNotice.tone}`}>{query.dropNotice.text}</p>
        )}
      </div>
    </div>
  );
}
