"use client";

import { useEffect, type ReactNode } from "react";

interface OverviewOverlayProps {
  title: string;
  subtitle?: string;
  open: boolean;
  onClose: () => void;
  children: ReactNode;
}

export function OverviewOverlay({ title, subtitle, open, onClose, children }: OverviewOverlayProps) {
  useEffect(() => {
    if (!open) {
      return;
    }
    const handleKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [onClose, open]);

  if (!open) {
    return null;
  }

  return (
    <div className="overlay-backdrop" onClick={onClose} style={{ display: "flex", alignItems: "center", justifyContent: "center" }}>
      <aside
        aria-label={title}
        aria-modal="true"
        onClick={(event) => event.stopPropagation()}
        role="dialog"
        style={{
          width: "min(1040px, 96vw)",
          height: "min(820px, 92vh)",
          background: "var(--app-surface-overlay)",
          borderRadius: 0,
          display: "flex",
          flexDirection: "column",
          boxShadow: "var(--app-shadow-overlay)",
          border: "1px solid var(--app-border-strong, var(--app-border))",
          overflow: "hidden",
        }}
      >
        <div
          style={{
            display: "flex",
            alignItems: "flex-start",
            justifyContent: "space-between",
            gap: "1rem",
            padding: "1rem 1.1rem",
            borderBottom: "1px solid var(--app-border-subtle)",
            background: "var(--app-surface-panel)",
          }}
        >
          <div style={{ minWidth: 0 }}>
            <h2 style={{ margin: 0, fontSize: "1rem", fontWeight: 700, color: "var(--app-text)" }}>{title}</h2>
            {subtitle ? <p style={{ margin: "0.35rem 0 0", fontSize: "0.86rem", color: "var(--app-text-dim)" }}>{subtitle}</p> : null}
          </div>
          <button
            aria-label="Close overview"
            onClick={onClose}
            type="button"
            style={{
              border: "1px solid var(--app-border)",
              background: "var(--app-surface-raised)",
              color: "var(--app-text)",
              borderRadius: 0,
              padding: "0.5rem 0.7rem",
              cursor: "pointer",
              fontSize: "0.85rem",
              fontWeight: 600,
            }}
          >
            Close
          </button>
        </div>
        <div style={{ flex: 1, minHeight: 0, overflowY: "auto", padding: "1rem 1.1rem 1.2rem" }}>
          {children}
        </div>
      </aside>
    </div>
  );
}
