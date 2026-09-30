"use client";

import { useEffect, useId, useRef, type CSSProperties, type HTMLAttributes, type ReactNode } from "react";

import { classNames } from "./classNames";

export interface ModalProps extends Omit<HTMLAttributes<HTMLDivElement>, "children"> {
  open: boolean;
  title: string;
  description?: string;
  children?: ReactNode;
  onClose: () => void;
  closeOnBackdrop?: boolean;
  overlayClassName?: string;
}

const overlayStyle: CSSProperties = {
  alignItems: "center",
  background: "rgba(15, 23, 42, 0.56)",
  display: "flex",
  inset: 0,
  justifyContent: "center",
  padding: 16,
  position: "fixed",
  zIndex: 1400,
};

const dialogStyle: CSSProperties = {
  background: "var(--app-surface-overlay)",
  border: "1px solid var(--app-border-strong, var(--app-border))",
  borderRadius: "var(--app-overlay-radius, 10px)",
  boxShadow: "var(--shadow-float)",
  color: "var(--app-text)",
  display: "grid",
  gap: 12,
  maxHeight: "85vh",
  maxWidth: "min(640px, 100%)",
  overflow: "auto",
  padding: "1.2rem",
  width: "100%",
};

const closeButtonStyle: CSSProperties = {
  alignItems: "center",
  background: "var(--app-surface-raised)",
  border: "none",
  borderRadius: "var(--app-btn-radius, 6px)",
  color: "var(--app-text)",
  cursor: "pointer",
  display: "inline-flex",
  fontSize: 16,
  flex: "0 0 auto",
  height: 28,
  justifyContent: "center",
  lineHeight: 1,
  width: 28,
};

const FOCUSABLE_SELECTOR =
  'a[href], button:not([disabled]), textarea:not([disabled]), input:not([disabled]):not([type="hidden"]), select:not([disabled]), [tabindex]:not([tabindex="-1"])';

function getFocusableElements(container: HTMLElement): HTMLElement[] {
  return Array.from(container.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR)).filter(
    (element) => !element.hasAttribute("disabled") && element.getAttribute("aria-hidden") !== "true",
  );
}

export function Modal({
  open,
  title,
  description,
  children,
  onClose,
  closeOnBackdrop = true,
  className,
  overlayClassName,
  style,
  ...props
}: ModalProps) {
  const titleId = useId();
  const descriptionId = useId();
  const dialogRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const previous = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const previousOverflow = document.body.style.overflow;
    const dialogElement = dialogRef.current;
    document.body.style.overflow = "hidden";

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        onClose();
        return;
      }
      if (event.key !== "Tab" || !dialogElement) {
        return;
      }
      const focusable = getFocusableElements(dialogElement);
      if (!focusable.length) {
        event.preventDefault();
        dialogElement.focus();
        return;
      }
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      const activeElement = document.activeElement;
      if (event.shiftKey && (activeElement === first || activeElement === dialogElement)) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };

    window.addEventListener("keydown", onKeyDown);
    const initialFocus = dialogElement ? getFocusableElements(dialogElement)[0] ?? dialogElement : null;
    requestAnimationFrame(() => initialFocus?.focus());

    return () => {
      window.removeEventListener("keydown", onKeyDown);
      document.body.style.overflow = previousOverflow;
      previous?.focus();
    };
  }, [onClose, open]);

  if (!open) {
    return null;
  }

  return (
    <div
      className={classNames("ui-modal-overlay", overlayClassName)}
      style={overlayStyle}
      role="presentation"
      onMouseDown={(event) => {
        if (closeOnBackdrop && event.target === event.currentTarget) {
          onClose();
        }
      }}
    >
      <div
        {...props}
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={description ? descriptionId : undefined}
        className={classNames("ui-modal", className)}
        style={{ ...dialogStyle, ...style }}
        tabIndex={-1}
      >
        <div
          style={{
            alignItems: "center",
            display: "flex",
            gap: 12,
            justifyContent: "space-between",
          }}
        >
          <h2
            id={titleId}
            style={{ margin: 0, fontSize: "1rem", fontWeight: 600, lineHeight: 1.3, fontFamily: "var(--font-display), sans-serif" }}
          >
            {title}
          </h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close modal"
            className="ui-modal__close focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]"
            style={closeButtonStyle}
          >
            <span aria-hidden="true">×</span>
          </button>
        </div>
        {description ? (
          <p id={descriptionId} style={{ margin: 0, color: "var(--app-text-muted)", fontSize: "0.85rem", lineHeight: 1.5 }}>
            {description}
          </p>
        ) : null}
        {children}
      </div>
    </div>
  );
}
