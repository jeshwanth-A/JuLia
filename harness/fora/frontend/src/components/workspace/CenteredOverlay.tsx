"use client";

import { useEffect, useId, type ReactNode } from "react";

type OverlaySize = "options" | "standard" | "wide";

type Props = {
  open: boolean;
  title: string;
  subtitle?: string;
  onClose: () => void;
  children: ReactNode;
  ariaLabel?: string;
  closeLabel?: string;
  panelClassName?: string;
  size?: OverlaySize;
  /** Settings already has its own chrome. Backdrop / Escape still apply. */
  hideHeader?: boolean;
  /** Let long content scroll inside the sheet. */
  scrollBody?: boolean;
};

export function CenteredOverlay({
  open,
  title,
  subtitle,
  onClose,
  children,
  ariaLabel,
  closeLabel,
  panelClassName,
  size = "standard",
  hideHeader = false,
  scrollBody = false,
}: Props) {
  useEffect(() => {
    if (!open) {
      return;
    }
    const handleKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        onClose();
      }
    };
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [onClose, open]);

  useEffect(() => {
    if (!open || typeof document === "undefined") {
      return;
    }
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = previousOverflow;
    };
  }, [open]);

  const subtitleId = useId();

  if (!open) {
    return null;
  }

  return (
    <div
      className="overlay-backdrop"
      data-overlay-backdrop="true"
      onClick={onClose}
    >
      <aside
        aria-label={ariaLabel || title}
        aria-describedby={!hideHeader && subtitle ? subtitleId : undefined}
        aria-modal="true"
        className={`overlay-panel overlay-panel--${size}${panelClassName ? ` ${panelClassName}` : ""}`}
        onClick={(event) => event.stopPropagation()}
        role="dialog"
      >
        {hideHeader ? null : (
          <div className="overlay-panel__header">
            <div>
              <h2>{title}</h2>
              {subtitle ? <p id={subtitleId}>{subtitle}</p> : null}
            </div>
            <button
              className="focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]"
              aria-label={closeLabel || `Close ${title}`}
              onClick={onClose}
              type="button"
            >
              Close
            </button>
          </div>
        )}
        <div className={`overlay-panel__body${scrollBody ? " overlay-panel__body--scroll" : ""}`}>
          {children}
        </div>
      </aside>
    </div>
  );
}
