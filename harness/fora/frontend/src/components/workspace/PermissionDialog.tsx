"use client";

import { useEffect, useState } from "react";
import { useOpenCodeContext } from "@/hooks/OpenCodeProvider";

export function PermissionDialog() {
  const { state, replyPermission } = useOpenCodeContext();
  const [submitting, setSubmitting] = useState<string | null>(null);

  const permission = state.permissions[0] ?? null;

  useEffect(() => {
    if (!permission) {
      return;
    }
    const handleKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        setSubmitting((current) => {
          if (current) return current;
          void replyPermission(permission.id, "reject");
          return current;
        });
      }
    };
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [permission, replyPermission]);

  if (!permission) {
    return null;
  }

  const handleReply = async (response: "once" | "always" | "reject") => {
    setSubmitting(permission.id);
    try {
      await replyPermission(permission.id, response);
    } finally {
      setSubmitting(null);
    }
  };

  return (
    <div className="permission-dialog-overlay" role="dialog" aria-modal="true" aria-labelledby="permission-dialog-title" onClick={() => {
      if (!submitting) void handleReply("reject");
    }} style={{
      position: "fixed",
      inset: 0,
      background: "rgba(2, 6, 23, 0.66)",
      display: "flex",
      alignItems: "center",
      justifyContent: "center",
      zIndex: 1400
    }}>
      <div className="permission-dialog-card" onClick={(event) => event.stopPropagation()} style={{
        background: "var(--app-surface-overlay)",
        borderRadius: 10,
        padding: "24px",
        maxWidth: "480px",
        width: "min(480px, calc(100vw - 40px))",
        boxShadow: "var(--app-shadow-overlay)",
        border: "1px solid var(--app-border-strong, var(--app-border))"
      }}>
        <div style={{ display: "flex", gap: "12px", alignItems: "center", marginBottom: "16px" }}>
          <div aria-hidden="true" style={{
            background: "var(--app-accent-subtle)",
            color: "var(--app-accent)",
            width: "40px", height: "40px",
            borderRadius: 8,
            display: "flex", alignItems: "center", justifyContent: "center",
            fontSize: "20px"
          }}>
            !
          </div>
          <div>
            <h3 id="permission-dialog-title" style={{ margin: 0, fontSize: "1.1rem" }}>Permission requested</h3>
            <p style={{ margin: 0, color: "var(--app-foreground-muted)", fontSize: "0.9rem" }}>
              Agent wants to use <strong>{permission.title || permission.type}</strong>
            </p>
          </div>
        </div>

        <div className="permission-dialog-input" style={{
          background: "var(--app-surface-raised)",
          padding: "12px",
          borderRadius: 8,
          fontFamily: "var(--font-mono, monospace)",
          fontSize: "0.85rem",
          whiteSpace: "pre-wrap",
          overflowWrap: "anywhere",
          maxHeight: "200px",
          overflowY: "auto",
          marginBottom: "24px",
          border: "1px solid var(--app-border)"
        }}>
          {JSON.stringify(permission.metadata, null, 2)}
        </div>

        <div style={{ display: "flex", gap: "12px", justifyContent: "flex-end" }}>
          <button
          type="button"
          className="cursor-pointer focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)] disabled:opacity-50 disabled:cursor-not-allowed"
            onClick={() => handleReply("reject")}
            disabled={submitting === permission.id}
            style={{
              padding: "8px 16px", borderRadius: 6, border: "1px solid var(--app-border)",
              background: "var(--app-surface-raised)", color: "var(--app-error)", fontWeight: 500
            }}
          >
            Deny
          </button>
          <button
          type="button"
          className="cursor-pointer focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)] disabled:opacity-50 disabled:cursor-not-allowed"
            onClick={() => handleReply("always")}
            disabled={submitting === permission.id}
            style={{
              padding: "8px 16px", borderRadius: 6, border: "1px solid var(--app-border)",
              background: "var(--app-surface-raised)", fontWeight: 500
            }}
          >
            Always allow
          </button>
          <button
          type="button"
          className="cursor-pointer focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)] disabled:opacity-50 disabled:cursor-not-allowed"
            autoFocus
            onClick={() => handleReply("once")}
            disabled={submitting === permission.id}
            style={{
              padding: "8px 16px", borderRadius: 6, border: "none",
              background: "var(--app-accent)", color: "#fff", fontWeight: 500
            }}
          >
            Allow once
          </button>
        </div>
      </div>
    </div>
  );
}
