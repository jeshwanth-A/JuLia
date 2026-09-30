"use client";

import { useState } from "react";

type Props = {
  submitting: boolean;
  onCancel: () => void;
  onSubmit: (note: string) => void;
};

export function SessionFeedbackComposer({ submitting, onCancel, onSubmit }: Props) {
  const [note, setNote] = useState("");

  const submit = () => {
    const next = note.trim();
    if (!next || submitting) {
      return;
    }
    onSubmit(next);
  };

  return (
    <form
      aria-busy={submitting}
      className="session-feedback-composer"
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
    >
      <textarea
        aria-label="Feedback note"
        className="session-feedback-composer__note"
        disabled={submitting}
        onChange={(event) => setNote(event.target.value)}
        placeholder="What went wrong?"
        rows={4}
        value={note}
      />
      <div className="session-feedback-composer__actions">
        <button
          className="session-heading-bar__export"
          disabled={submitting}
          onClick={onCancel}
          type="button"
        >
          Cancel
        </button>
        <button className="session-heading-bar__export" disabled={submitting} type="submit">
          Submit
        </button>
      </div>
    </form>
  );
}
