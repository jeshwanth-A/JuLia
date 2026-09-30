"use client";

import { useEffect } from "react";
import type {
  ChangeEvent,
  ClipboardEvent,
  DragEvent,
  KeyboardEvent,
  RefObject,
  SyntheticEvent,
} from "react";
import { AudioLines, Loader2, Mic, Paperclip, PencilLine, SendHorizontal, Square } from "lucide-react";

import { SearchableDropdown } from "@/components/ui/SearchableDropdown";
import { toast } from "@/lib/toast";
import { ModelSelector } from "./ModelSelector";
import type { AttachedReference } from "./queryBarTypes";
import { isAudioCapableModel, SUPPORTED_ATTACHMENT_ACCEPT, withTriggerPrefix } from "./queryBarUtils";
import { QueryAttachments } from "./QueryAttachments";
import { requestDirectVoiceRecordToggle, useDirectVoiceRecord } from "./useDirectVoiceRecord";
import { requestQueryMicToggle, useQueryMic } from "./useQueryMic";

const CONTROL_A11Y_CLASSES =
  "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)] disabled:cursor-not-allowed disabled:opacity-50";

interface AttachmentManagerProps {
  attachedReferences: AttachedReference[];
  disabled: boolean;
  fileInputRef: RefObject<HTMLInputElement | null>;
  handleCursorUpdate: (event: SyntheticEvent<HTMLTextAreaElement>) => void;
  handleDragLeave: (event: DragEvent<HTMLDivElement>) => void;
  handleDragOver: (event: DragEvent<HTMLDivElement>) => void;
  handleDrop: (event: DragEvent<HTMLDivElement>) => void;
  handleFileSelect: (event: ChangeEvent<HTMLInputElement>) => void;
  handleKeyDown: (event: KeyboardEvent<HTMLTextAreaElement>) => void;
  handlePaste: (event: ClipboardEvent<HTMLTextAreaElement>) => void;
  handleTextChange: (event: ChangeEvent<HTMLTextAreaElement>) => void;
  inputId: string;
  isDragOver: boolean;
  isSlashSubmissionAllowed: boolean;
  onDraw?: () => void;
  onOpenOptions?: () => void;
  onAttachAudio?: (file: File, options?: { autoSend?: boolean }) => void;
  onRemoveReference: (reference: AttachedReference) => void;
  onSubmit: () => void;
  optionsOpen?: boolean;
  submitLabel?: string;
  submitDisabled: boolean;
  textareaRef: RefObject<HTMLTextAreaElement | null>;
  value: string;
  micRequestKey?: number;
  voiceRequestKey?: number;
  sttModel?: string;
  onTranscript?: (text: string) => void;
  model: string;
  modelOptions: string[];
  defaultModelValue?: string | null;
  defaultThinkingValue?: string | null;
  favoriteModels?: string[];
  thinkingValue: string;
  visibleThinkingOptions: string[];
  thinkingDisabled?: boolean;
  modelOpenRequestKey?: number;
  thinkingOpenRequestKey?: number;
  onChangeModel?: (model: string) => void;
  onSetDefaultModel?: (model: string) => void;
  onToggleFavoriteModel?: (model: string) => void;
  onChangeThinking?: (thinking: string) => void;
  onSetDefaultThinking?: (thinking: string) => void;
}

export function AttachmentManager({
  attachedReferences,
  disabled,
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
  isDragOver,
  isSlashSubmissionAllowed,
  onDraw,
  onOpenOptions,
  onAttachAudio,
  onRemoveReference,
  onSubmit,
  optionsOpen = false,
  submitLabel = "Send query",
  submitDisabled,
  textareaRef,
  value,
  micRequestKey = 0,
  voiceRequestKey = 0,
  sttModel,
  onTranscript,
  model,
  modelOptions,
  defaultModelValue,
  defaultThinkingValue,
  favoriteModels,
  thinkingValue,
  visibleThinkingOptions,
  thinkingDisabled,
  modelOpenRequestKey,
  thinkingOpenRequestKey,
  onChangeModel,
  onSetDefaultModel,
  onToggleFavoriteModel,
  onChangeThinking,
  onSetDefaultThinking,
}: AttachmentManagerProps) {
  const shortcutPlaceholder = "Tab mode - / commands - @ files/folders - # tools/skills/plugins";
  const audioSupported = isAudioCapableModel(model);
  const voiceRecord = useDirectVoiceRecord({
    inputId,
    disabled: disabled || !audioSupported || micRequestKey > 0,
    onAttachAudio: (file, options) => onAttachAudio?.(file, options),
  });
  const mic = useQueryMic({
    inputId,
    disabled,
    sttModel,
    onTranscript: (text) => onTranscript?.(text),
  });
  const micActive = mic.phase !== "idle";

  useEffect(() => {
    if (micRequestKey > 0) {
      requestQueryMicToggle(inputId);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [micRequestKey]);

  useEffect(() => {
    if (voiceRequestKey > 0) {
      if (!audioSupported) {
        toast.error("The selected model does not support direct audio input.");
        return;
      }
      if (micActive) {
        toast.error("Speech-to-text mic is active — stop it before recording audio.");
        return;
      }
      requestDirectVoiceRecordToggle(inputId);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [voiceRequestKey]);

  return (
    <div
      className={`query-bar query-bar--floating${isDragOver ? " query-bar--drag-over" : ""}`}
      onDragLeave={handleDragLeave}
      onDragOver={handleDragOver}
      onDrop={handleDrop}
    >
      {isDragOver && (
        <div className="query-drop-overlay" aria-hidden="true">
          Drop files or tools to attach
        </div>
      )}

      <div className="query-bar__controls-row">
        <div className="query-bar__left-actions">
          <button
            aria-label="Attach file"
            className={`query-circle-btn ${CONTROL_A11Y_CLASSES}`}
            disabled={disabled}
            onClick={() => fileInputRef.current?.click()}
            title="Attach file"
            type="button"
          >
            <Paperclip aria-hidden="true" className="query-action-icon" strokeWidth={2} />
          </button>

          {onDraw && (
            <button
              aria-label="Open drawing tool"
              className={`query-circle-btn ${CONTROL_A11Y_CLASSES}`}
              disabled={disabled}
              onClick={onDraw}
              title="Draw (/draw)"
              type="button"
            >
              <PencilLine aria-hidden="true" className="query-action-icon" strokeWidth={2} />
            </button>
          )}
        </div>

        <div className="query-bar__center-controls">
          <ModelSelector
            inputId={inputId}
            model={model}
            modelOptions={modelOptions}
            defaultModelValue={defaultModelValue}
            favoriteModels={favoriteModels}
            onChangeModel={onChangeModel}
            onSetDefaultModel={onSetDefaultModel}
            onToggleFavoriteModel={onToggleFavoriteModel}
            openRequestKey={modelOpenRequestKey}
          />

          <label className="query-toolbar-field query-toolbar-field--thinking">
            <SearchableDropdown
              aria-label={`${inputId}-thinking-level`}
              className="query-inline-select query-inline-select--opaque"
              onValueChange={(val) => onChangeThinking?.(val)}
              value={thinkingValue}
              options={visibleThinkingOptions.map((opt) => ({ label: opt, value: opt, disabled: Boolean(thinkingDisabled) }))}
              getOptionContextActions={
                onSetDefaultThinking
                  ? (option) => [{
                      label: option.value === defaultThinkingValue ? "Default thinking" : "Set as default",
                      disabled: option.value === defaultThinkingValue,
                      onSelect: () => onSetDefaultThinking(option.value),
                    }]
                  : undefined
              }
              renderLabel={(option) => (
                <>
                  {option.label}
                  {option.value === defaultThinkingValue ? (
                    <span aria-hidden="true" className="sdd-option__default-badge"> (default)</span>
                  ) : null}
                </>
              )}
              renderTriggerLabel={(option) => option.label}
              searchPlaceholder="Search levels..."
              placeholder="Level"
              preferUpward={true}
              showSearch={false}
              openRequestKey={thinkingOpenRequestKey}
            />
          </label>
        </div>

        <div className="query-bar__right-actions">
          <button
            aria-label="Options"
            aria-expanded={optionsOpen}
            aria-haspopup="dialog"
            className={`query-options-trigger ${CONTROL_A11Y_CLASSES}${optionsOpen ? " query-options-trigger--active" : ""}`}
            onClick={onOpenOptions}
            title="Options"
            type="button"
          >
            Options
          </button>

          <button
            aria-label={
              voiceRecord.isRecording
                ? "Stop voice recording (/voice)"
                : audioSupported
                  ? "Record direct audio attachment (/voice)"
                  : "Model does not support audio input"
            }
            aria-pressed={voiceRecord.isRecording}
            className={`query-circle-btn ${CONTROL_A11Y_CLASSES}${voiceRecord.isRecording ? " query-circle-btn--active" : ""}`}
            disabled={disabled || !audioSupported || micActive}
            onClick={() => {
              void voiceRecord.toggle();
            }}
            title={
              voiceRecord.isRecording
                ? "Stop voice recording (/voice)"
                : audioSupported
                  ? "Record direct audio attachment (/voice)"
                  : "Selected model does not support direct audio"
            }
            type="button"
          >
            {voiceRecord.isRecording ? (
              <Square aria-hidden="true" className="query-action-icon" strokeWidth={2} />
            ) : (
              <AudioLines aria-hidden="true" className="query-action-icon" strokeWidth={2} />
            )}
          </button>

          <button
            aria-label={
              mic.phase === "recording"
                ? "Stop recording"
                : mic.phase === "transcribing"
                  ? "Transcribing…"
                  : "Record voice (/mic)"
            }
            aria-pressed={micActive}
            className={`query-circle-btn ${CONTROL_A11Y_CLASSES}${micActive ? " query-circle-btn--active" : ""}`}
            disabled={disabled || mic.phase === "transcribing"}
            onClick={() => {
              void mic.toggle();
            }}
            title={
              mic.phase === "recording"
                ? "Stop recording (/mic)"
                : mic.phase === "transcribing"
                  ? "Transcribing…"
                  : "Record voice (/mic)"
            }
            type="button"
          >
            {mic.phase === "recording" ? (
              <Square aria-hidden="true" className="query-action-icon" strokeWidth={2} />
            ) : mic.phase === "transcribing" ? (
              <Loader2 aria-hidden="true" className="query-action-icon motion-safe:animate-spin" strokeWidth={2} />
            ) : (
              <Mic aria-hidden="true" className="query-action-icon" strokeWidth={2} />
            )}
          </button>

          <button
            aria-label={submitLabel}
            className={`enter-send-btn query-bar__send ${CONTROL_A11Y_CLASSES}`}
            disabled={
              disabled
              || (submitDisabled && !isSlashSubmissionAllowed)
              || (!value.trim() && attachedReferences.length === 0)
            }
            onClick={onSubmit}
            title={`${submitLabel} (Enter)`}
            type="button"
          >
            <SendHorizontal aria-hidden="true" className="query-send-icon" strokeWidth={2.2} />
          </button>
        </div>
      </div>

      <div className="query-bar__main">
        <QueryAttachments
          references={attachedReferences}
          getTitle={(reference) => reference.detail || withTriggerPrefix(reference.trigger, reference.token)}
          onRemove={onRemoveReference}
        />

        <textarea
          aria-label="Agent query input"
          autoFocus
          className="query-input query-input--floating"
          disabled={disabled}
          id={inputId}
          ref={textareaRef}
          onChange={handleTextChange}
          onClick={handleCursorUpdate}
          onKeyDown={handleKeyDown}
          onPaste={handlePaste}
          onSelect={handleCursorUpdate}
          placeholder={shortcutPlaceholder}
          rows={1}
          value={value}
        />
      </div>

      <input
        accept={SUPPORTED_ATTACHMENT_ACCEPT}
        ref={fileInputRef}
        multiple={false}
        onChange={handleFileSelect}
        style={{ display: "none" }}
        type="file"
      />
    </div>
  );
}
