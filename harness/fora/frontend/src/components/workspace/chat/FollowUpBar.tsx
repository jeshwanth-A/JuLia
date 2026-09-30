"use client";

import React, { useRef, useState } from "react";

interface SavedContextNoteView {
  id: string;
  messageId: string;
  text: string;
  orderIndex: number;
  source?: Record<string, unknown> | null;
}

interface FollowUpBarProps {
  messageId: string;
  savedChatMemoryNotes: SavedContextNoteView[];
  onClearSaved: (messageId: string) => Promise<void> | void;
  onDeleteSaved: (messageId: string, noteId: string) => Promise<void> | void;
  onSave: (messageId: string, text: string) => Promise<void> | void;
  onSubmit: (messageId: string, text: string) => void;
  onUpdateSaved: (messageId: string, noteId: string, text: string) => Promise<void> | void;
}

export function FollowUpBar({
  messageId,
  savedChatMemoryNotes,
  onClearSaved,
  onDeleteSaved,
  onSave,
  onSubmit,
  onUpdateSaved,
}: FollowUpBarProps) {
  const [text, setText] = useState("");
  const [expanded, setExpanded] = useState(false);
  const [saving, setSaving] = useState(false);
  const [editingNoteId, setEditingNoteId] = useState<string | null>(null);
  const [editingText, setEditingText] = useState("");
  const [pendingDeleteId, setPendingDeleteId] = useState<string | null>(null);
  const [pendingClear, setPendingClear] = useState(false);
  const [updating, setUpdating] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const saveButtonRef = useRef<HTMLButtonElement>(null);
  const submitButtonRef = useRef<HTMLButtonElement>(null);
  const sortedNotes = [...savedChatMemoryNotes].sort((left, right) => {
    if (left.orderIndex === right.orderIndex) {
      return left.id.localeCompare(right.id);
    }
    return left.orderIndex - right.orderIndex;
  });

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

  const handleSaveEdit = async () => {
    const noteId = editingNoteId;
    const trimmed = editingText.trim();
    if (!noteId || !trimmed || updating) return;
    try {
      setUpdating(true);
      await onUpdateSaved(messageId, noteId, trimmed);
      setEditingNoteId(null);
      setEditingText("");
    } finally {
      setUpdating(false);
    }
  };

  const handleDeleteConfirmed = async (noteId: string) => {
    if (updating) return;
    try {
      setUpdating(true);
      await onDeleteSaved(messageId, noteId);
      setPendingDeleteId(null);
    } finally {
      setUpdating(false);
    }
  };

  const handleClearConfirmed = async () => {
    if (updating) return;
    try {
      setUpdating(true);
      await onClearSaved(messageId);
      setPendingClear(false);
    } finally {
      setUpdating(false);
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

  const savedSummaryLabel = sortedNotes.length === 1
    ? "1 saved context note"
    : `${sortedNotes.length} saved context notes`;

  const savedMemoryStatus = sortedNotes.length > 0 ? (
    <>
      <span className="ric-followup__memory-pill" title={sortedNotes.map((note) => note.text).join("\n")}>
        {savedSummaryLabel}
      </span>
      <button
        type="button"
        className="ric-followup__clear"
        onClick={() => {
          setExpanded(true);
          setPendingClear(true);
        }}
      >
        Clear saved context
      </button>
    </>
  ) : null;

  if (!expanded) {
    return (
      <div className={`ric-followup${savedMemoryStatus ? " ric-followup--collapsed" : ""}`} data-followup-message-id={messageId}>
        <button
          type="button"
          aria-expanded={false}
          className="ric-followup__trigger"
          onClick={() => {
            setExpanded(true);
            requestAnimationFrame(() => inputRef.current?.focus());
          }}
        >
          <span aria-hidden="true" className="ric-followup__trigger-icon">+</span>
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
          aria-label="Follow-up message"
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
          {saving ? "Saving…" : "Save to project context"}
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
      {sortedNotes.length > 0 && (
        <div className="ric-followup__saved">
          <div className="ric-followup__saved-header">
            <div className="ric-followup__saved-summary">
              <span className="ric-followup__saved-title">Saved context</span>
              <span className="ric-followup__saved-detail">Saved to this project and attached to this response.</span>
              <span className="ric-followup__saved-count">{savedSummaryLabel}</span>
            </div>
            <button type="button" className="ric-followup__clear" onClick={() => setPendingClear(true)}>Clear saved context</button>
          </div>
          {pendingClear && (
            <div className="ric-followup__confirm" role="alertdialog" aria-label="Delete saved context?">
              <span className="ric-followup__confirm-title">Delete saved context?</span>
              <span className="ric-followup__confirm-copy">
                Forge will stop using these notes. Deletion is preserved so old context cannot silently recreate them.
              </span>
              <span className="ric-followup__confirm-actions">
                <button type="button" className="ric-followup__delete" disabled={updating} onClick={handleClearConfirmed}>Delete</button>
                <button type="button" className="ric-followup__save" disabled={updating} onClick={() => setPendingClear(false)}>Cancel</button>
              </span>
            </div>
          )}
          <ul className="ric-followup__saved-list">
            {sortedNotes.map((note, index) => (
              <li key={note.id} className="ric-followup__saved-item">
                <span className="ric-followup__saved-order">{index + 1}.</span>
                {editingNoteId === note.id ? (
                  <span className="ric-followup__edit">
                    <input
                      aria-label={`Edit saved context ${index + 1}`}
                      className="ric-followup__input"
                      onChange={(event) => setEditingText(event.target.value)}
                      onKeyDown={(event) => {
                        if (event.key === "Escape") {
                          setEditingNoteId(null);
                          setEditingText("");
                        }
                        if (event.key === "Enter") {
                          event.preventDefault();
                          void handleSaveEdit();
                        }
                      }}
                      value={editingText}
                    />
                    <span className="ric-followup__row-actions">
                      <button type="button" className="ric-followup__save" disabled={!editingText.trim() || updating} onClick={() => void handleSaveEdit()}>Save</button>
                      <button type="button" className="ric-followup__delete" disabled={updating} onClick={() => {
                        setEditingNoteId(null);
                        setEditingText("");
                      }}>Cancel</button>
                    </span>
                  </span>
                ) : (
                  <>
                    <span className="ric-followup__saved-body">
                      <span className="ric-followup__saved-text">{note.text}</span>
                      <span className="ric-followup__saved-source">Under this assistant response</span>
                    </span>
                    <details className="ric-followup__why">
                      <summary>Why remembered?</summary>
                      <span>You saved this under an assistant response in this project.</span>
                    </details>
                    <span className="ric-followup__row-actions">
                      <button
                        type="button"
                        className="ric-followup__save"
                        onClick={() => {
                          setPendingDeleteId(null);
                          setEditingNoteId(note.id);
                          setEditingText(note.text);
                        }}
                      >
                        Edit
                      </button>
                      <button
                        type="button"
                        aria-label={`Delete saved context ${index + 1}`}
                        className="ric-followup__delete"
                        onClick={() => setPendingDeleteId(note.id)}
                      >
                        Delete
                      </button>
                    </span>
                  </>
                )}
                {pendingDeleteId === note.id && (
                  <div className="ric-followup__confirm" role="alertdialog" aria-label="Delete saved context?">
                    <span className="ric-followup__confirm-title">Delete saved context?</span>
                    <span className="ric-followup__confirm-copy">
                      Forge will stop using this note. If it influenced a memory candidate, deletion is preserved so old context cannot silently recreate it.
                    </span>
                    <span className="ric-followup__confirm-actions">
                      <button type="button" className="ric-followup__delete" disabled={updating} onClick={() => void handleDeleteConfirmed(note.id)}>Delete</button>
                      <button type="button" className="ric-followup__save" disabled={updating} onClick={() => setPendingDeleteId(null)}>Cancel</button>
                    </span>
                  </div>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
