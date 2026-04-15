"use client";

import React, { useRef, useState } from "react";

interface FollowUpBarProps {
  messageId: string;
  savedChatMemoryNotes: string[];
  onClearSaved: (messageId: string) => void;
  onDeleteSaved: (messageId: string, index: number) => void;
  onSave: (messageId: string, text: string) => Promise<void> | void;
  onSubmit: (messageId: string, text: string) => void;
}

export function FollowUpBar({
  messageId,
  savedChatMemoryNotes,
  onClearSaved,
  onDeleteSaved,
  onSave,
  onSubmit,
}: FollowUpBarProps) {
  const [text, setText] = useState("");
  const [expanded, setExpanded] = useState(false);
  const [saving, setSaving] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const saveButtonRef = useRef<HTMLButtonElement>(null);
  const submitButtonRef = useRef<HTMLButtonElement>(null);

  const handleSubmit = () => {
    const trimmed = text.trim();
    if (!trimmed) return;
    onSubmit(messageId, trimmed);
    setText("");
    setExpanded(false);
  };

  const handleSave = async () => {
    const trimmed = text.trim();
    if (!trimmed || saving) return;
    try {
      setSaving(true);
      await onSave(messageId, trimmed);
      setText("");
      requestAnimationFrame(() => inputRef.current?.focus());
    } finally {
      setSaving(false);
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
    if (e.key === "Escape") {
      setText("");
      setExpanded(false);
      inputRef.current?.blur();
    }
    if (
      e.key === "ArrowRight" &&
      (e.currentTarget.selectionStart ?? 0) === text.length &&
      (e.currentTarget.selectionEnd ?? 0) === text.length
    ) {
      e.preventDefault();
      saveButtonRef.current?.focus();
    }
  };

  const handleActionKeyDown = (
    e: React.KeyboardEvent<HTMLButtonElement>,
    target: "save" | "submit",
  ) => {
    if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
      e.preventDefault();
      if (target === "save") {
        submitButtonRef.current?.focus();
      } else {
        saveButtonRef.current?.focus();
      }
      return;
    }
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      if (target === "save") {
        void handleSave();
      } else {
        handleSubmit();
      }
    }
  };

  const savedSummaryLabel = savedChatMemoryNotes.length === 1
    ? "Saved in this chat"
    : `${savedChatMemoryNotes.length} saved in this chat`;

  const savedMemoryStatus = savedChatMemoryNotes.length > 0 ? (
    <>
      <span className="ric-followup__memory-pill" title={savedChatMemoryNotes.join("\n")}>
        {savedSummaryLabel}
      </span>
      <button
        type="button"
        className="ric-followup__clear"
        onClick={() => onClearSaved(messageId)}
      >
        Clear saved
      </button>
    </>
  ) : null;

  if (!expanded) {
    return (
      <div className={`ric-followup${savedMemoryStatus ? " ric-followup--collapsed" : ""}`} data-followup-message-id={messageId}>
        <button
          type="button"
          className="ric-followup__trigger"
          onClick={() => {
            setExpanded(true);
            requestAnimationFrame(() => inputRef.current?.focus());
          }}
        >
          <span className="ric-followup__trigger-icon">+</span>
          <span>Add a follow-up</span>
        </button>
        {savedMemoryStatus}
      </div>
    );
  }

  return (
    <div className="ric-followup ric-followup--expanded" data-followup-message-id={messageId}>
      <div className="ric-followup__composer">
        <input
          ref={inputRef}
          type="text"
          className="ric-followup__input"
          placeholder="Add context, ask a follow-up, or refine..."
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={handleKeyDown}
          autoFocus
        />
        <button
          ref={saveButtonRef}
          type="button"
          className="ric-followup__save"
          disabled={!text.trim() || saving}
          onClick={() => {
            void handleSave();
          }}
          onKeyDown={(e) => handleActionKeyDown(e, "save")}
        >
          {saving ? "Saving..." : "Save"}
        </button>
        <button
          ref={submitButtonRef}
          type="button"
          className="ric-followup__submit"
          onClick={handleSubmit}
          disabled={!text.trim()}
          onKeyDown={(e) => handleActionKeyDown(e, "submit")}
        >
          Send
        </button>
      </div>
      {savedChatMemoryNotes.length > 0 && (
        <div className="ric-followup__saved">
          <div className="ric-followup__saved-header">
            <div className="ric-followup__saved-summary">
              <span className="ric-followup__saved-title">Saved follow-ups</span>
              <span className="ric-followup__saved-count">{savedSummaryLabel}</span>
            </div>
            <button type="button" className="ric-followup__clear" onClick={() => onClearSaved(messageId)}>Clear saved</button>
          </div>
          <ul className="ric-followup__saved-list">
            {savedChatMemoryNotes.map((note, index) => (
              <li key={`${messageId}-saved-${index}`} className="ric-followup__saved-item">
                <span className="ric-followup__saved-order">{index + 1}.</span>
                <span className="ric-followup__saved-text">{note}</span>
                <button type="button" aria-label={`Delete saved follow-up ${index + 1}`} className="ric-followup__delete" onClick={() => onDeleteSaved(messageId, index)}>×</button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
