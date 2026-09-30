"use client";

import { useCallback, useEffect, useId, useRef } from "react";

interface ConfirmDialogProps {
  open: boolean;
  title: string;
  description: string;
  children?: React.ReactNode;
  confirmLabel?: string;
  cancelLabel?: string;
  tone?: "default" | "danger";
  isPending?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}

const FOCUSABLE_SELECTOR =
  'a[href], button:not([disabled]), textarea:not([disabled]), input:not([disabled]):not([type="hidden"]), select:not([disabled]), [tabindex]:not([tabindex="-1"])';

function getFocusableElements(container: HTMLElement): HTMLElement[] {
  return Array.from(container.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR)).filter(
    (element) => !element.hasAttribute("disabled") && element.getAttribute("aria-hidden") !== "true",
  );
}

export function ConfirmDialog({
  open,
  title,
  description,
  children,
  confirmLabel = "Confirm",
  cancelLabel = "Cancel",
  tone = "default",
  isPending = false,
  onConfirm,
  onCancel,
}: ConfirmDialogProps) {
  const titleId = useId();
  const descriptionId = useId();
  const dialogRef = useRef<HTMLDivElement>(null);
  const confirmRef = useRef<HTMLButtonElement>(null);
  const restoreFocusRef = useRef<HTMLElement | null>(null);
  const handleCancel = useCallback(() => {
    if (isPending) return;
    onCancel();
  }, [isPending, onCancel]);

  const palette = tone === "danger"
    ? {
        badgeBg: "rgba(239, 68, 68, 0.14)",
        badgeColor: "rgb(248, 113, 113)",
        badgeLabel: "Destructive action",
        buttonBg: "var(--app-error, rgb(239, 68, 68))",
      }
    : {
        badgeBg: "var(--app-accent-soft)",
        badgeColor: "var(--app-accent)",
        badgeLabel: "Please confirm",
        buttonBg: "var(--app-accent)",
      };

  useEffect(() => {
    if (!open) {
      return;
    }
    const dialogElement = dialogRef.current;
    if (!dialogElement) {
      return;
    }
    restoreFocusRef.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const initialFocus = confirmRef.current ?? getFocusableElements(dialogElement)[0] ?? dialogElement;
    requestAnimationFrame(() => initialFocus.focus());

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        handleCancel();
        return;
      }
      if (event.key !== "Tab") {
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
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      restoreFocusRef.current?.focus();
      restoreFocusRef.current = null;
    };
  }, [handleCancel, open]);

  if (!open) {
    return null;
  }

  return (
    <div
      aria-hidden={false}
      onClick={handleCancel}
      role="presentation"
      style={{
        position: "fixed",
        inset: 0,
        background: "rgba(8, 12, 23, 0.75)",
        backdropFilter: "blur(6px)",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        zIndex: 1400,
        padding: 20,
      }}
    >
      <div
        aria-describedby={descriptionId}
        aria-labelledby={titleId}
        aria-modal="true"
        onClick={(event) => event.stopPropagation()}
        ref={dialogRef}
        role="dialog"
        tabIndex={-1}
        style={{
          width: "min(480px, 100%)",
          background: "var(--app-surface-overlay)",
          border: "1px solid var(--app-border-strong, rgba(148, 163, 184, 0.22))",
          borderRadius: 10,
          boxShadow: "var(--app-shadow-overlay, 0 28px 80px rgba(15, 23, 42, 0.42))",
          padding: 20,
          display: "flex",
          flexDirection: "column",
          gap: 14,
        }}
      >
        <div
          style={{
            alignSelf: "flex-start",
            padding: "0.32rem 0.6rem",
            borderRadius: 999,
            background: palette.badgeBg,
            color: palette.badgeColor,
            fontSize: 12,
            fontWeight: 700,
            letterSpacing: "0.04em",
            textTransform: "uppercase",
          }}
        >
          {palette.badgeLabel}
        </div>
        <h2 id={titleId} style={{ margin: 0, fontSize: 17, fontWeight: 600, lineHeight: 1.3 }}>
          {title}
        </h2>
        <p
          id={descriptionId}
          style={{
            margin: 0,
            color: "var(--app-text-muted)",
            fontSize: 13.5,
            lineHeight: 1.55,
          }}
        >
          {description}
        </p>
        {children ? <div>{children}</div> : null}
        <div style={{ display: "flex", justifyContent: "flex-end", gap: 10, paddingTop: 4 }}>
          <button
            className="focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)] motion-safe:transition-colors motion-safe:duration-150"
            aria-label={cancelLabel}
            disabled={isPending}
            onClick={handleCancel}
            style={{
              minWidth: 96,
              minHeight: 36,
              borderRadius: 6,
              border: "1px solid var(--app-border)",
              background: "var(--app-surface-raised)",
              color: "var(--app-text)",
              padding: "0.45rem 1rem",
              fontWeight: 600,
              cursor: isPending ? "not-allowed" : "pointer",
              opacity: isPending ? 0.6 : 1,
            }}
            type="button"
          >
            {cancelLabel}
          </button>
          <button
            className="focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)] motion-safe:transition-colors motion-safe:duration-150"
            aria-label={confirmLabel}
            disabled={isPending}
            onClick={onConfirm}
            ref={confirmRef}
            style={{
              minWidth: 112,
              minHeight: 36,
              borderRadius: 6,
              border: "none",
              background: palette.buttonBg,
              color: "white",
              padding: "0.45rem 1.1rem",
              fontWeight: 600,
              cursor: isPending ? "progress" : "pointer",
              opacity: isPending ? 0.82 : 1,
            }}
            type="button"
          >
            {isPending ? "Working…" : confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
}
