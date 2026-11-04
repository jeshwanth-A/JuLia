"use client";

import { useEffect, useMemo, useState } from "react";

import { TOAST_EVENT, type ToastPayload, type ToastTone } from "@/lib/toast";

interface ToastItem {
  id: number;
  message: string;
  tone: ToastTone;
}

const AUTO_DISMISS_MS = 3600;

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
    const timers = new Set<number>();
    const handler = (event: Event) => {
      const detail = (event as CustomEvent<ToastPayload>).detail;
      const message = String(detail?.message ?? "").trim();
      if (!message) {
        return;
      }
      const tone = detail?.tone ?? "info";
      const id = nextId;
      nextId += 1;

      setToasts((current) => [...current, { id, message, tone }].slice(-4));
      const timer = window.setTimeout(() => {
        timers.delete(timer);
        setToasts((current) => current.filter((item) => item.id !== id));
      }, AUTO_DISMISS_MS);
      timers.add(timer);
    };
    window.addEventListener(TOAST_EVENT, handler as EventListener);
    return () => {
      window.removeEventListener(TOAST_EVENT, handler as EventListener);
      timers.forEach((timer) => window.clearTimeout(timer));
      timers.clear();
    };
  }, []);

  const visible = useMemo(() => toasts, [toasts]);

  return (
    <div
      aria-atomic="false"
      aria-live="polite"
      role="status"
      style={{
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
        return (
          <div
            key={item.id}
            style={{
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
            {item.message}
          </div>
        );
      })}
    </div>
  );
}
