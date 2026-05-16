"use client";

import { useEffect, useState } from "react";

import { AttachmentManager } from "@/components/workspace/queryBar/AttachmentManager";
import { FileReferenceMenu } from "@/components/workspace/queryBar/FileReferenceMenu";
import { ForgeIrbDock } from "@/components/workspace/irb/ForgeIrbDock";
import { QueryOptionsPanel } from "@/components/workspace/queryBar/QueryOptionsPanel";
import { QueryToolbar } from "@/components/workspace/queryBar/QueryToolbar";
import { SlashCommandMenu } from "@/components/workspace/queryBar/SlashCommandMenu";
import type { QueryBarProps } from "@/components/workspace/queryBar/queryBarTypes";
import { useQueryBarController } from "@/components/workspace/queryBar/useQueryBarController";

export function QueryBar(props: QueryBarProps) {
  const query = useQueryBarController(props);
  const [optionsOpen, setOptionsOpen] = useState(false);

  useEffect(() => {
    if (!optionsOpen) {
      return;
    }
    const closeOnOutsidePointer = (event: PointerEvent) => {
      const target = event.target instanceof Element ? event.target : null;
      if (!target) {
        return;
      }
      if (target.closest(".query-options-panel") || target.closest(".query-options-trigger")) {
        return;
      }
      setOptionsOpen(false);
    };
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setOptionsOpen(false);
      }
    };

    document.addEventListener("pointerdown", closeOnOutsidePointer);
    document.addEventListener("keydown", closeOnEscape);
    return () => {
      document.removeEventListener("pointerdown", closeOnOutsidePointer);
      document.removeEventListener("keydown", closeOnEscape);
    };
  }, [optionsOpen]);

  const suggestionProps = {
    suggestions: query.suggestions,
    selectedIndex: query.selectedIndex,
    activeKey: query.activeSuggestion?.key,
    onSelect: query.applySuggestion,
    onHover: query.setSelectedIndex,
  };

  const activeIrb = query.activeIrb;
  const dockIrb = activeIrb ?? null;

  return (
    <div className={`query-shell${query.shellExpanded ? " query-shell--expanded" : ""}${dockIrb ? " query-shell--has-interaction" : ""}`}>
      {dockIrb ? (
        <ForgeIrbDock
          activeIrb={dockIrb}
          expanded={query.interactionExpanded}
          onAction={query.onIrbAction}
          onToggleExpanded={() => query.setInteractionExpanded((current) => !current)}
        />
      ) : null}

      <QueryToolbar
        inputId={query.inputId}
        showModeTabs={query.showModeTabs}
        mode={query.mode}
        showKeyboardHint={query.showKeyboardHint}
        thinkingValue={query.thinkingValue}
        visibleThinkingOptions={query.visibleThinkingOptions}
        model={query.model}
        modelOptions={query.modelOptions}
        defaultModelValue={query.defaultModelValue}
        defaultThinkingValue={query.defaultThinkingValue}
        modelOpenRequestKey={query.modelOpenRequestKey}
        thinkingOpenRequestKey={query.thinkingOpenRequestKey}
        thinkingDisabled={query.thinkingDisabled}
        onChangeMode={query.onChangeMode}
        onChangeThinking={query.onChangeThinking}
        onChangeModel={query.onChangeModel}
        onSetDefaultModel={query.onSetDefaultModel}
        onSetDefaultThinking={query.onSetDefaultThinking}
      />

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
      />

      {optionsOpen ? (
        <QueryOptionsPanel
          inputId={query.inputId}
          controlPolicy={query.controlPolicy}
          controlPolicyOptions={query.controlPolicyOptions}
          continuationMode={query.continuationMode}
          continuationModeOptions={query.continuationModeOptions}
          taskationMode={query.taskationMode}
          taskationModeOptions={query.taskationModeOptions}
          accessScopeOptions={query.accessScopeOptions}
          memoryScopeOptions={query.memoryScopeOptions}
          capabilitySelection={query.capabilitySelection}
          capabilitySelectionOptions={query.capabilitySelectionOptions}
          accessScope={query.accessScope}
          memoryScope={query.memoryScope}
          keyboardShortcuts={query.keyboardShortcuts}
          onChangeControlPolicy={query.onChangeControlPolicy}
          onChangeContinuationMode={query.onChangeContinuationMode}
          onChangeTaskationMode={query.onChangeTaskationMode}
          onChangeAccessScope={query.onChangeAccessScope}
          onChangeMemoryScope={query.onChangeMemoryScope}
          onChangeCapabilitySelection={query.onChangeCapabilitySelection}
          onChangeKeyboardShortcut={query.setKeyboardShortcut}
          onResetKeyboardShortcuts={query.resetKeyboardShortcuts}
        />
      ) : null}

      {query.showSuggestions && query.activeToken?.trigger === "/" ? (
        <SlashCommandMenu {...suggestionProps} />
      ) : null}

      {query.showSuggestions && query.activeToken && query.activeToken.trigger !== "/" ? (
        <FileReferenceMenu trigger={query.activeToken.trigger} {...suggestionProps} />
      ) : null}

      {query.dropNotice && (
        <p className={`query-drop-notice query-drop-notice--${query.dropNotice.tone}`}>{query.dropNotice.text}</p>
      )}
    </div>
  );
}
