"use client";

import type { AttachedReference } from "./queryBarTypes";

interface QueryAttachmentsProps {
  references: AttachedReference[];
  getTitle: (reference: AttachedReference) => string;
  onRemove: (reference: AttachedReference) => void;
}

export function QueryAttachments({
  references,
  getTitle,
  onRemove,
}: QueryAttachmentsProps) {
  if (references.length === 0) {
    return null;
  }

  return (
    <div className="query-bar__attachments">
      {references.map((reference) => (
        <div
          key={reference.key}
          className="route-chip query-bar__attachment"
          title={getTitle(reference)}
        >
          <span className="query-bar__attachment-label">
            {reference.trigger}{reference.label}
          </span>
          <button
            type="button"
            className="query-bar__attachment-remove"
            onClick={() => onRemove(reference)}
            title={`Remove ${reference.label}`}
          >
            <svg suppressHydrationWarning width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M18 6L6 18M6 6l12 12" />
            </svg>
          </button>
        </div>
      ))}
    </div>
  );
}
