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
    return { border: "#22c55e", background: "rgba(34, 197, 94, 0.14)" };
  }
  if (tone === "warning") {
    return { border: "#f59e0b", background: "rgba(245, 158, 11, 0.14)" };
  }
  if (tone === "error") {
    return { border: "#ef4444", background: "rgba(239, 68, 68, 0.14)" };
  }
  return { border: "#3b82f6", background: "rgba(59, 130, 246, 0.14)" };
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

  if (!visible.length) {
    return null;
  }

  return (
    <div
      aria-atomic="false"
      aria-live="polite"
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
            role="status"
            style={{
              border: `1px solid ${colors.border}`,
              background: colors.background,
              color: "var(--app-text)",
              borderRadius: 0,
              padding: "10px 12px",
              boxShadow: "0 6px 18px rgba(0, 0, 0, 0.24)",
              backdropFilter: "blur(8px)",
              fontSize: 13,
            }}
          >
            {item.message}
          </div>
        );
      })}
    </div>
  );
}
