"use client";

import { useEffect, useState } from "react";

type Props = {
  title: string;
  onTitleCommit: (next: string) => void;
  onExport: () => void;
  onFeedback: () => void;
  onViewWork: () => void;
  onTokenUsage: () => void;
  isFullscreen?: boolean;
  onToggleFullscreen?: () => void;
};

export function SessionHeadingBar({
  title,
  onTitleCommit,
  onExport,
  onFeedback,
  onViewWork,
  onTokenUsage,
  isFullscreen = false,
  onToggleFullscreen,
}: Props) {
  const [draft, setDraft] = useState(title);
  useEffect(() => {
    setDraft(title);
  }, [title]);

  const commit = () => {
    const next = draft.trim();
    if (!next || next === title.trim()) {
      setDraft(title);
      return;
    }
    onTitleCommit(next);
  };

  return (
    <header className="session-heading-bar">
      <input
        aria-label="Session heading"
        className="session-heading-bar__title"
        onBlur={commit}
        onChange={(event) => setDraft(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === "Enter") {
            event.preventDefault();
            commit();
          }
          if (event.key === "Escape") {
            event.preventDefault();
            setDraft(title);
          }
        }}
        placeholder="Heading of the session"
        value={draft}
      />
      <div className="session-heading-bar__actions">
        <button className="session-heading-bar__work" onClick={onViewWork} type="button">
          view work
        </button>
        <button className="session-heading-bar__usage" onClick={onTokenUsage} type="button">
          token usage
        </button>
        <button className="session-heading-bar__export" onClick={onExport} type="button">
          export
        </button>
        <button className="session-heading-bar__feedback" onClick={onFeedback} type="button">
          feedback
        </button>
        {onToggleFullscreen && (
          <button
            aria-pressed={isFullscreen}
            className={`session-heading-bar__fullscreen${isFullscreen ? " session-heading-bar__fullscreen--active" : ""}`}
            onClick={onToggleFullscreen}
            title={isFullscreen ? "Exit full screen (Esc)" : "Full screen session"}
            type="button"
          >
            {isFullscreen ? "exit full screen" : "full screen"}
          </button>
        )}
      </div>
    </header>
  );
}
