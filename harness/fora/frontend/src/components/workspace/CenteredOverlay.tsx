"use client";

import { useEffect, useRef, type KeyboardEvent as ReactKeyboardEvent, type ReactNode } from "react";

const openOverlayStack: symbol[] = [];
let bodyScrollLockCount = 0;
let previousBodyOverflow = "";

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
  const panelRef = useRef<HTMLElement>(null);
  const startedOnBackdrop = useRef(false);
  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;

  useEffect(() => {
    if (!open) {
      return;
    }
    const overlayId = Symbol();
    openOverlayStack.push(overlayId);
    const handleKey = (event: KeyboardEvent) => {
      if (event.key === "Escape" && openOverlayStack[openOverlayStack.length - 1] === overlayId) {
        event.preventDefault();
        onCloseRef.current();
      }
    };
    window.addEventListener("keydown", handleKey);
    return () => {
      window.removeEventListener("keydown", handleKey);
      const index = openOverlayStack.indexOf(overlayId);
      if (index !== -1) {
        openOverlayStack.splice(index, 1);
      }
    };
  }, [open]);

  useEffect(() => {
    if (!open || typeof document === "undefined") {
      return;
    }
    if (bodyScrollLockCount === 0) {
      previousBodyOverflow = document.body.style.overflow;
      document.body.style.overflow = "hidden";
    }
    bodyScrollLockCount += 1;
    return () => {
      bodyScrollLockCount -= 1;
      if (bodyScrollLockCount === 0) {
        document.body.style.overflow = previousBodyOverflow;
      }
    };
  }, [open]);

  useEffect(() => {
    if (!open) {
      return;
    }
    const previousFocus = document.activeElement;
    const panel = panelRef.current;
    const focusable = panel?.querySelector<HTMLElement>(
      'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])',
    );
    (focusable ?? panel)?.focus();
    return () => {
      if (previousFocus instanceof HTMLElement && previousFocus.isConnected) {
        previousFocus.focus();
      }
    };
  }, [open]);

  const trapFocus = (event: ReactKeyboardEvent<HTMLElement>) => {
    if (event.key !== "Tab") {
      return;
    }
    const panel = panelRef.current;
    if (!panel) {
      return;
    }
    const focusable = Array.from(panel.querySelectorAll<HTMLElement>(
      'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])',
    )).filter((element) => !element.closest("[hidden]"));
    if (focusable.length === 0) {
      event.preventDefault();
      panel.focus();
      return;
    }
    const first = focusable[0];
    const last = focusable[focusable.length - 1];
    if (event.shiftKey && (document.activeElement === first || !panel.contains(document.activeElement))) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && (document.activeElement === last || !panel.contains(document.activeElement))) {
      event.preventDefault();
      first.focus();
    }
  };

  if (!open) {
    return null;
  }

  return (
    <div
      className="overlay-backdrop"
      data-overlay-backdrop="true"
      onPointerDown={(event) => {
        startedOnBackdrop.current = event.target === event.currentTarget;
      }}
      onClick={(event) => {
        const shouldClose = startedOnBackdrop.current || event.detail === 0;
        startedOnBackdrop.current = false;
        if (shouldClose) {
          onClose();
        }
      }}
    >
      <aside
        aria-label={ariaLabel || title}
        aria-modal="true"
        className={`overlay-panel overlay-panel--${size}${panelClassName ? ` ${panelClassName}` : ""}`}
        onKeyDown={trapFocus}
        onClick={(event) => event.stopPropagation()}
        ref={panelRef}
        role="dialog"
        tabIndex={-1}
      >
        {hideHeader ? null : (
          <div className="overlay-panel__header">
            <div>
              <h2>{title}</h2>
              {subtitle ? <p>{subtitle}</p> : null}
            </div>
            <button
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
