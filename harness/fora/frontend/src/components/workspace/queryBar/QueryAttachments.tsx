"use client";

import { AudioLines } from "lucide-react";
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
      {references.map((reference) => {
        const isAudio =
          reference.detail?.toLowerCase() === "audio" ||
          /\.(wav|webm|mp3|m4a|ogg|aac|flac)$/i.test(reference.label);

        return (
          <div
            key={reference.key}
            className="route-chip query-bar__attachment"
            title={getTitle(reference)}
          >
            {isAudio && (
              <AudioLines
                aria-hidden="true"
                className="query-bar__attachment-icon"
                width={12}
                height={12}
                strokeWidth={2}
                style={{ display: "inline-block", marginRight: "4px", verticalAlign: "middle" }}
              />
            )}
            <span className="query-bar__attachment-label">
              {reference.trigger}{reference.label}
            </span>
            <button
              type="button"
              className="query-bar__attachment-remove focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]"
              onClick={() => onRemove(reference)}
              aria-label={`Remove ${reference.label}`}
              title={`Remove ${reference.label}`}
            >
              <svg aria-hidden="true" suppressHydrationWarning width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <path d="M18 6L6 18M6 6l12 12" />
              </svg>
            </button>
          </div>
        );
      })}
    </div>
  );
}
