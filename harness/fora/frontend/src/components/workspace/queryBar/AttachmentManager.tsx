"use client";

import type {
  ChangeEvent,
  ClipboardEvent,
  DragEvent,
  KeyboardEvent,
  RefObject,
  SyntheticEvent,
} from "react";
import { Paperclip, PencilLine, SendHorizontal } from "lucide-react";

import type { AttachedReference } from "./queryBarTypes";
import { SUPPORTED_ATTACHMENT_ACCEPT, withTriggerPrefix } from "./queryBarUtils";
import { QueryAttachments } from "./QueryAttachments";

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
  onRemoveReference: (reference: AttachedReference) => void;
  onSubmit: () => void;
  optionsOpen?: boolean;
  submitLabel?: string;
  submitDisabled: boolean;
  textareaRef: RefObject<HTMLTextAreaElement | null>;
  value: string;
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
  onRemoveReference,
  onSubmit,
  optionsOpen = false,
  submitLabel = "Send query",
  submitDisabled,
  textareaRef,
  value,
}: AttachmentManagerProps) {
  const shortcutPlaceholder = "Tab mode - / commands - @ files/drawings/skills - # tools";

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

      <div className="query-bar__left-actions">
        <button
          aria-label="Attach file"
          className="query-circle-btn"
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
            className="query-circle-btn"
            disabled={disabled}
            onClick={onDraw}
            title="Draw (/draw)"
            type="button"
          >
            <PencilLine aria-hidden="true" className="query-action-icon" strokeWidth={2} />
          </button>
        )}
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

      <div className="query-bar__right-actions">
        <button
          aria-label="Options"
          aria-expanded={optionsOpen}
          className={`query-options-trigger${optionsOpen ? " query-options-trigger--active" : ""}`}
          onClick={onOpenOptions}
          type="button"
        >
          Options
        </button>

        <button
          aria-label={submitLabel}
          className="enter-send-btn query-bar__send"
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
