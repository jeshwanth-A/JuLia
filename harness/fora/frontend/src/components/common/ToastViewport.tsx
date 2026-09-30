"use client";

import { useEffect, useMemo, useState } from "react";

import { TOAST_EVENT, type ToastPayload, type ToastTone } from "@/lib/toast";

interface ToastItem {
  id: number;
  message: string;
  tone: ToastTone;
}

const AUTO_DISMISS_MS = 3600;

const TONE_META: Record<ToastTone, { icon: string; label: string }> = {
  success: { icon: "\u2713", label: "Success" },
  warning: { icon: "!", label: "Warning" },
  error: { icon: "\u2715", label: "Error" },
  info: { icon: "i", label: "Info" },
};

function toneColors(tone: ToastTone): { border: string; background: string } {
  if (tone === "success") {
    return { border: "var(--app-success)", background: "color-mix(in srgb, var(--app-success) 14%, var(--app-surface-overlay) 86%)" };
  }
  if (tone === "warning") {
    return { border: "var(--app-warning)", background: "color-mix(in srgb, var(--app-warning) 14%, var(--app-surface-overlay) 86%)" };
  }
  if (tone === "error") {
    return { border: "var(--app-error)", background: "color-mix(in srgb, var(--app-error) 14%, var(--app-surface-overlay) 86%)" };
  }
  return { border: "var(--app-accent)", background: "color-mix(in srgb, var(--app-accent) 14%, var(--app-surface-overlay) 86%)" };
}

export function ToastViewport() {
  const [toasts, setToasts] = useState<ToastItem[]>([]);

  useEffect(() => {
    let nextId = 1;
    const handler = (event: Event) => {
      const detail = (event as CustomEvent<ToastPayload>).detail;
      const message = String(detail?.message ?? "").trim();
      if (!message) {
        return;
      }
      const tone = detail?.tone ?? "info";
      const id = nextId;
      nextId += 1;

      setToasts((current) => [...current, { id, message, tone }]);
      window.setTimeout(() => {
        setToasts((current) => current.filter((item) => item.id !== id));
      }, AUTO_DISMISS_MS);
    };
    window.addEventListener(TOAST_EVENT, handler as EventListener);
    return () => {
      window.removeEventListener(TOAST_EVENT, handler as EventListener);
    };
  }, []);

  const visible = useMemo(() => toasts.slice(-4), [toasts]);

  return (
    <div
      role="status"
      aria-atomic="false"
      aria-live="polite"
      aria-relevant="additions"
      style={{
        pointerEvents: visible.length ? "auto" : "none",
        position: "fixed",
        right: 18,
        bottom: 18,
        zIndex: 1400,
        display: "flex",
        flexDirection: "column",
        gap: 8,
        width: "min(360px, calc(100vw - 36px))",
      }}
    >
      {visible.map((item) => {
        const colors = toneColors(item.tone);
        const meta = TONE_META[item.tone] ?? TONE_META.info;
        return (
          <div
            key={item.id}
            data-tone={item.tone}
            style={{
              alignItems: "flex-start",
              display: "flex",
              gap: 8,
              border: `1px solid ${colors.border}`,
              borderLeftWidth: 3,
              background: colors.background,
              color: "var(--app-text)",
              borderRadius: 8,
              padding: "10px 12px",
              boxShadow: "var(--app-shadow-overlay)",
              fontSize: 13,
              lineHeight: 1.45,
            }}
          >
            <span
              aria-hidden="true"
              style={{
                alignItems: "center",
                border: `1px solid ${colors.border}`,
                borderRadius: 999,
                color: colors.border,
                display: "inline-flex",
                flex: "0 0 auto",
                fontSize: 10,
                fontWeight: 700,
                height: 16,
                justifyContent: "center",
                marginTop: 2,
                width: 16,
              }}
            >
              {meta.icon}
            </span>
            <span className="sr-only">{meta.label}: </span>
            <span style={{ minWidth: 0, overflowWrap: "anywhere" }}>{item.message}</span>
          </div>
        );
      })}
    </div>
  );
}
